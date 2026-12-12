"""主/子物品级联与数据清理规则。

1. 物品状态变为"售出"：全部子物品（递归）同步置为 sold，并记录 sold_via_parent_id，
   子物品侧显示"由主物品售出，去主物品查看"。
2. 物品挂到另一个物品下（成为子物品）：其状态被清空并改为 child（子物品）。
   子物品状态不可由用户单独修改；解除挂靠时该物品恢复为 idle（闲置）。
3. 删除物品：递归删除子物品及其所有记录；图片引用移除（图片本体留给图库清理）。
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import (
    ImageRef, Item, ItemTag, RechargeRecord, STATUS_CHILD,
    Todo, UsageRecord, ValueRecord, ITEM_REF_TYPES, UNAVAILABLE_STATUSES,
)


def descendant_ids(db: Session, item_id: int) -> list[int]:
    """所有后代物品 id（不含自身）。"""
    result, frontier = [], [item_id]
    while frontier:
        rows = db.query(Item.id).filter(Item.parent_item_id.in_(frontier)).all()
        ids = [r[0] for r in rows if r[0] not in result and r[0] != item_id]
        result.extend(ids)
        frontier = ids
    return result


def subtree_ids(db: Session, item_id: int) -> list[int]:
    return [item_id] + descendant_ids(db, item_id)


def _log_status(db: Session, item_id: int, from_status: str | None,
                to_status: str, display_date: date | None, notes: str,
                record_date: date | None = None):
    """写状态变更使用记录。from/to 必须显式传入：调用点常先改对象状态再记日志，
    依赖 item.status 会把 from_status 记成新状态（历史 bug）。
    record_date 是实际操作日期（补录历史时可指定），display_date 是用户看到的日期。"""
    db.add(UsageRecord(
        item_id=item_id, record_date=record_date or date.today(),
        display_date=display_date or record_date or date.today(),
        action="status_change", from_status=from_status, to_status=to_status,
        notes=notes,
    ))


def _status_before_sold(db: Session, item: Item) -> str:
    """物品"变为售出"之前的状态：取最近一条 to_status=sold 记录的 from_status。"""
    db.flush()  # autoflush=False：保证同事务内刚写入的记录可见
    rec = (
        db.query(UsageRecord)
        .filter(UsageRecord.item_id == item.id, UsageRecord.action == "status_change",
                UsageRecord.to_status == "sold")
        .order_by(UsageRecord.id.desc())
        .first()
    )
    if rec and rec.from_status and rec.from_status != "sold":
        return rec.from_status
    return "idle"


def status_locked(item: Item) -> bool:
    """子物品状态是否锁定：被挂靠的物品状态由主物品决定，用户不能单独修改。"""
    return item.parent_item_id is not None or item.status == STATUS_CHILD


def change_status(db: Session, item: Item, new_status: str,
                  display_date: date | None = None, notes: str = "",
                  record_date: date | None = None) -> None:
    if item.status == new_status:
        return
    old = item.status
    item.status = new_status
    _log_status(db, item.id, old, new_status, display_date, notes, record_date)
    if new_status in UNAVAILABLE_STATUSES and old not in UNAVAILABLE_STATUSES:
        pass  # 不可用日期由 usage_records 推导，无需冗余存储
    if new_status == "sold":
        for child_id in descendant_ids(db, item.id):
            child = db.get(Item, child_id)
            if child and child.status != "sold":
                prev = child.status
                child.status = "sold"
                child.sold_via_parent_id = item.id
                _log_status(db, child.id, prev, "sold", display_date,
                            f"随主物品「{item.name}」售出", record_date)
    elif old == "sold" and new_status != "sold":
        # 主物品退出售出状态时，解除子物品的"随主售出"标记，并把子物品恢复为
        # 它"随主售出"之前的状态（取最近一条 to_status=sold 记录的 from_status）
        for child_id in descendant_ids(db, item.id):
            child = db.get(Item, child_id)
            if child and child.sold_via_parent_id == item.id:
                child.sold_via_parent_id = None
                if child.status == "sold":
                    prev = _status_before_sold(db, child)
                    child.status = prev
                    _log_status(db, child.id, "sold", prev, display_date,
                                f"主物品「{item.name}」退出售出，恢复状态", record_date)


def is_descendant(db: Session, ancestor_id: int, maybe_child_id: int) -> bool:
    return maybe_child_id in descendant_ids(db, ancestor_id)


def move_under(db: Session, item: Item, new_parent_id: int | None) -> None:
    """挂靠/解除挂靠。

    成为子物品：状态清空并改为 child（自身及整棵子树），同时清空"随主物品售出"标记。
    解除挂靠：清空"随主物品售出"标记；随主售出中的物品恢复原状态，子物品恢复 idle。
    """
    if new_parent_id == item.id:
        raise ValueError("不能把自己挂到自己下面")
    if new_parent_id is not None:
        parent = db.get(Item, new_parent_id)
        if not parent:
            raise ValueError("目标主物品不存在")
        if parent.status in ("sold", "scrapped"):
            raise ValueError("目标主物品已售出/报废，不能挂靠")
        if is_descendant(db, item.id, new_parent_id):
            raise ValueError("不能挂靠到自己的子物品下")
    was_attached = item.parent_item_id is not None
    item.parent_item_id = new_parent_id
    if new_parent_id is not None:
        ids = subtree_ids(db, item.id)
        # 挂靠后状态清空并变为"子物品"：状态由主物品决定，用户不可再单独修改
        for node_id in ids:
            node = item if node_id == item.id else db.get(Item, node_id)
            if node is None:
                continue
            node.sold_via_parent_id = None  # 换了主物品，不再"随旧主物品售出"
            if node.status != STATUS_CHILD:
                _log_status(db, node_id, node.status, STATUS_CHILD,
                            None, f"挂靠到主物品「{parent.name}」，状态变为子物品")
                node.status = STATUS_CHILD
    elif was_attached:
        item.sold_via_parent_id = None
        if item.status == "sold":
            # 随主物品售出中的物品被解除挂靠：恢复到售出前状态（原为子物品则恢复闲置）
            prev = _status_before_sold(db, item)
            if prev == STATUS_CHILD:
                prev = "idle"
            _log_status(db, item.id, "sold", prev, None, "解除挂靠，恢复原状态")
            item.status = prev
        elif item.status == STATUS_CHILD:
            # 解除挂靠：状态清空，恢复为闲置
            _log_status(db, item.id, STATUS_CHILD, "idle", None, "解除挂靠，状态恢复为闲置")
            item.status = "idle"


def delete_subtree(db: Session, item: Item) -> int:
    """递归删除物品子树。返回删除数量。图片引用移除，图片本体留给图库清理。"""
    ids = subtree_ids(db, item.id)
    # 子树外的物品可能仍"随"本子树内的主物品售出（挂靠后移动过），先解除引用再删
    db.query(Item).filter(Item.sold_via_parent_id.in_(ids)).update(
        {"sold_via_parent_id": None}, synchronize_session=False)
    db.query(RechargeRecord).filter(RechargeRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(UsageRecord).filter(UsageRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(ValueRecord).filter(ValueRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(ItemTag).filter(ItemTag.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(Todo).filter(Todo.item_id.in_(ids)).update({"item_id": None}, synchronize_session=False)
    db.query(ImageRef).filter(
        ImageRef.ref_type.in_(ITEM_REF_TYPES), ImageRef.ref_id.in_(ids)
    ).delete(synchronize_session=False)
    n = len(ids)
    db.query(Item).filter(Item.id.in_(ids)).delete(synchronize_session=False)
    return n

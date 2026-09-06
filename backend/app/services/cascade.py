"""主/子物品级联与数据清理规则。

1. 物品状态变为"售出"：全部子物品（递归）同步置为 sold，并记录 sold_via_parent_id，
   子物品侧显示"由主物品售出，去主物品查看"。
2. 物品挂到另一个物品下（成为子物品）：其自身及子树的售出记录全部归档（archived），
   即"变为子物品后就不再有自己的售出信息"。
3. 删除物品：递归删除子物品及其所有记录；图片引用移除（图片本体留给图库清理）。
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import (
    ImageRef, Item, ItemTag, PlanItemLink, PurchaseRecord, SaleRecord,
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


def _log_status(db: Session, item: Item, new_status: str, display_date: date | None, notes: str):
    db.add(UsageRecord(
        item_id=item.id, record_date=date.today(),
        display_date=display_date or date.today(),
        action="status_change", from_status=item.status, to_status=new_status,
        notes=notes,
    ))


def change_status(db: Session, item: Item, new_status: str,
                  display_date: date | None = None, notes: str = "") -> None:
    if item.status == new_status:
        return
    old = item.status
    item.status = new_status
    _log_status(db, item, new_status, display_date, notes)
    if new_status in UNAVAILABLE_STATUSES and old not in UNAVAILABLE_STATUSES:
        pass  # 不可用日期由 usage_records 推导，无需冗余存储
    if new_status == "sold":
        for child_id in descendant_ids(db, item.id):
            child = db.get(Item, child_id)
            if child and child.status != "sold":
                child.status = "sold"
                child.sold_via_parent_id = item.id
                _log_status(db, child, "sold", display_date, f"随主物品「{item.name}」售出")
    elif old == "sold" and new_status != "sold":
        # 主物品退出售出状态时，解除子物品的"随主售出"标记
        for child_id in descendant_ids(db, item.id):
            child = db.get(Item, child_id)
            if child and child.sold_via_parent_id == item.id:
                child.sold_via_parent_id = None


def is_descendant(db: Session, ancestor_id: int, maybe_child_id: int) -> bool:
    return maybe_child_id in descendant_ids(db, ancestor_id)


def move_under(db: Session, item: Item, new_parent_id: int | None) -> None:
    """挂靠/解除挂靠。成为子物品时，自身及子树的售出记录归档。"""
    if new_parent_id == item.id:
        raise ValueError("不能把自己挂到自己下面")
    if new_parent_id is not None:
        parent = db.get(Item, new_parent_id)
        if not parent:
            raise ValueError("目标主物品不存在")
        if is_descendant(db, item.id, new_parent_id):
            raise ValueError("不能挂靠到自己的子物品下")
    item.parent_item_id = new_parent_id
    if new_parent_id is not None:
        ids = subtree_ids(db, item.id)
        db.query(SaleRecord).filter(
            SaleRecord.item_id.in_(ids), SaleRecord.archived == False,  # noqa: E712
        ).update({"archived": True}, synchronize_session=False)


def archive_sale_records(db: Session, item_ids: list[int]) -> None:
    if item_ids:
        db.query(SaleRecord).filter(SaleRecord.item_id.in_(item_ids)).update(
            {"archived": True}, synchronize_session=False
        )


def delete_subtree(db: Session, item: Item) -> int:
    """递归删除物品子树。返回删除数量。图片引用移除，图片本体留给图库清理。"""
    ids = subtree_ids(db, item.id)
    db.query(PurchaseRecord).filter(PurchaseRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(SaleRecord).filter(SaleRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(UsageRecord).filter(UsageRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(ValueRecord).filter(ValueRecord.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(ItemTag).filter(ItemTag.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(PlanItemLink).filter(PlanItemLink.item_id.in_(ids)).delete(synchronize_session=False)
    db.query(Todo).filter(Todo.item_id.in_(ids)).update({"item_id": None}, synchronize_session=False)
    db.query(ImageRef).filter(
        ImageRef.ref_type.in_(ITEM_REF_TYPES), ImageRef.ref_id.in_(ids)
    ).delete(synchronize_session=False)
    n = len(ids)
    db.query(Item).filter(Item.id.in_(ids)).delete(synchronize_session=False)
    return n

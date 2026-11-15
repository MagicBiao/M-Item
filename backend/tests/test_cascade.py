"""cascade.py 级联规则测试。"""
import pytest

from app.models import Item, PurchaseRecord, SaleRecord, UsageRecord
from app.services import cascade


def _item(name="X", **kw):
    return Item(name=name, **kw)


def test_descendant_ids(db):
    root = _item("root")
    db.add(root)
    db.flush()
    c1 = _item("c1")
    db.add(c1)
    db.flush()
    c1.parent_item_id = root.id
    gc = _item("gc")
    db.add(gc)
    db.flush()
    gc.parent_item_id = c1.id
    db.flush()
    assert set(cascade.descendant_ids(db, root.id)) == {c1.id, gc.id}
    assert set(cascade.subtree_ids(db, root.id)) == {root.id, c1.id, gc.id}


def test_change_status_sold_cascades_to_children(db):
    root = _item("root")
    db.add(root)
    db.flush()
    child = _item("child")
    db.add(child)
    db.flush()
    child.parent_item_id = root.id
    db.flush()

    cascade.change_status(db, root, "sold", display_date=None, notes="售出")
    assert child.status == "sold"
    assert child.sold_via_parent_id == root.id


def test_change_status_unsold_restores_children(db):
    root = _item("root", status="in_use")
    db.add(root)
    db.flush()
    child = _item("child", status="in_use")
    db.add(child)
    db.flush()
    child.parent_item_id = root.id
    db.flush()

    cascade.change_status(db, root, "sold")
    assert child.status == "sold" and child.sold_via_parent_id == root.id

    # 主物品退出售出：子物品恢复为"随主售出"前的状态
    cascade.change_status(db, root, "idle")
    assert child.status == "in_use"
    assert child.sold_via_parent_id is None
    # 恢复动作也写入了使用记录，可追溯
    db.flush()
    recs = db.query(UsageRecord).filter(UsageRecord.item_id == child.id)\
        .order_by(UsageRecord.id.desc()).all()
    assert len(recs) == 2
    assert (recs[0].from_status, recs[0].to_status) == ("sold", "in_use")  # 恢复记录
    assert (recs[1].from_status, recs[1].to_status) == ("in_use", "sold")  # 随主售出记录


def test_move_under_prevents_cycles(db):
    a = _item("a")
    db.add(a)
    db.flush()
    b = _item("b")
    db.add(b)
    db.flush()
    b.parent_item_id = a.id
    db.flush()

    with pytest.raises(ValueError):
        cascade.move_under(db, a, a.id)  # 挂到自己
    with pytest.raises(ValueError):
        cascade.move_under(db, a, b.id)  # 挂到自己的子物品（防环）


def test_move_under_archives_sale_records(db):
    a = _item("a", status="sold")
    db.add(a)
    db.flush()
    db.add(SaleRecord(item_id=a.id, deal_price=100, final_price=100, archived=False))
    db.flush()
    b = _item("b")
    db.add(b)
    db.flush()

    cascade.move_under(db, a, b.id)  # a 挂到 b 下
    rec = db.query(SaleRecord).filter(SaleRecord.item_id == a.id).first()
    assert rec.archived is True


def test_delete_subtree_removes_all_records(db):
    root = _item("root")
    db.add(root)
    db.flush()
    child = _item("child")
    db.add(child)
    db.flush()
    child.parent_item_id = root.id
    db.flush()
    db.add(PurchaseRecord(item_id=root.id, price=10))
    db.add(SaleRecord(item_id=child.id, deal_price=10))
    db.flush()

    outside = _item("outside", status="sold", sold_via_parent_id=root.id)
    db.add(outside)
    db.flush()

    n = cascade.delete_subtree(db, root)
    assert n == 2
    assert db.query(Item).filter(Item.id.in_([root.id, child.id])).count() == 0
    assert db.query(PurchaseRecord).filter(PurchaseRecord.item_id == root.id).count() == 0
    assert db.query(SaleRecord).filter(SaleRecord.item_id == child.id).count() == 0
    # 子树外仍随主售出的引用被解除，避免悬挂
    db.expire_all()
    assert db.get(Item, outside.id).sold_via_parent_id is None

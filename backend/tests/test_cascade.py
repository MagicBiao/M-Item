"""cascade.py 级联规则测试。"""
from datetime import date

import pytest

from app.models import Item, RechargeRecord, UsageRecord, ValueRecord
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


def test_move_under_rejects_sold_parent(db):
    sold_parent = _item("已售主物品", status="sold")
    db.add(sold_parent)
    db.flush()
    a = _item("a")
    db.add(a)
    db.flush()
    with pytest.raises(ValueError):
        cascade.move_under(db, a, sold_parent.id)


def test_move_under_clears_sold_via_marker(db):
    """挂靠/解除挂靠都必须清掉"随主物品售出"标记，避免残留导致状态永远无法恢复（审阅 P1）。"""
    parent = _item("parent")
    old_parent = _item("旧主物品")
    db.add_all([parent, old_parent])
    db.flush()
    a = _item("a", status="sold", sold_via_parent_id=old_parent.id)
    db.add(a)
    db.flush()
    cascade.move_under(db, a, parent.id)
    db.flush()
    assert a.sold_via_parent_id is None
    assert a.status == "child"


def test_detach_sold_via_parent_restores_status(db):
    parent = _item("parent")
    db.add(parent)
    db.flush()
    a = _item("a")
    db.add(a)
    db.flush()
    cascade.move_under(db, a, parent.id)
    db.flush()
    cascade.change_status(db, parent, "sold")  # 子物品随主售出
    db.flush()
    assert a.status == "sold" and a.sold_via_parent_id == parent.id

    cascade.move_under(db, a, None)  # 解除挂靠：不应卡死在 sold
    db.flush()
    assert a.sold_via_parent_id is None
    assert a.status == "idle"


def test_move_under_sets_child_status_for_whole_subtree(db):
    """挂靠后状态清空为 child（自身与整棵子树），解除挂靠恢复 idle（v1.2）。"""
    parent = _item("parent", status="in_use")
    db.add(parent)
    db.flush()
    item = _item("item", status="lent")
    db.add(item)
    db.flush()
    child = _item("child", status="fault")
    db.add(child)
    db.flush()
    child.parent_item_id = item.id
    db.flush()

    cascade.move_under(db, item, parent.id)
    db.flush()
    assert item.status == "child"
    assert child.status == "child"
    assert cascade.status_locked(item) is True
    assert cascade.status_locked(child) is True

    # 解除挂靠：仅该物品恢复 idle，其子树仍为子物品
    cascade.move_under(db, item, None)
    db.flush()
    assert item.status == "idle"
    assert child.status == "child"
    assert cascade.status_locked(item) is False


def test_delete_subtree_removes_all_records(db):
    root = _item("root")
    db.add(root)
    db.flush()
    child = _item("child")
    db.add(child)
    db.flush()
    child.parent_item_id = root.id
    db.flush()
    db.add(RechargeRecord(item_id=root.id, price=10))
    db.add(ValueRecord(item_id=child.id, value_date=date(2025, 1, 1), value=10))
    db.add(UsageRecord(item_id=root.id, record_date=date(2025, 1, 1),
                       display_date=date(2025, 1, 1), action="use_count", count_delta=1))
    db.flush()

    outside = _item("outside", status="sold", sold_via_parent_id=root.id)
    db.add(outside)
    db.flush()

    n = cascade.delete_subtree(db, root)
    assert n == 2
    assert db.query(Item).filter(Item.id.in_([root.id, child.id])).count() == 0
    assert db.query(RechargeRecord).filter(RechargeRecord.item_id == root.id).count() == 0
    assert db.query(ValueRecord).filter(ValueRecord.item_id == child.id).count() == 0
    assert db.query(UsageRecord).filter(UsageRecord.item_id == root.id).count() == 0
    # 子树外仍随主售出的引用被解除，避免悬挂
    db.expire_all()
    assert db.get(Item, outside.id).sold_via_parent_id is None

"""充值记录、使用记录、价值记录。

- 虚拟物品充值（原购买记录）：增删改后自动汇总 item.total_cost；
- 价值记录（v1.2 起合并原售出记录）：时间 + 内容 + 当前价值，物品当前价值取最新一条；
- 使用记录 use_count 会同步增减 item.use_count。
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Item, RechargeRecord, UsageRecord, ValueRecord, USER_SETTABLE_STATUSES
from app.schemas import RechargeIn, UsageIn, ValueRecordIn
from app.services import cascade

router = APIRouter(tags=["records"])


def _get_item(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    return item


def _recalc_total_cost(db: Session, item: Item) -> None:
    if item.virtual_type not in ("onetime", "monthly", "yearly"):
        return
    recs = db.query(RechargeRecord).filter(RechargeRecord.item_id == item.id).all()
    total = sum(
        (r.final_price if r.final_price is not None else r.price) for r in recs
    )
    item.total_cost = round(total, 2)


def _ensure_rechargeable(item: Item) -> None:
    """只有续费型虚拟物品有充值记录（实物价格已并入物品字段）。"""
    if item.item_type != "virtual" or item.virtual_type not in ("onetime", "monthly", "yearly"):
        raise HTTPException(400, "只有单次/包月/包年的虚拟物品可以添加充值记录；"
                                "实物价格请在物品编辑页填写")


# ---- 充值记录 ----

@router.post("/items/{item_id}/recharges")
def create_recharge(item_id: int, body: RechargeIn, db: Session = Depends(get_db)):
    item = _get_item(db, item_id)
    _ensure_rechargeable(item)
    manual = body.final_price is not None
    rec = RechargeRecord(
        item_id=item_id, record_type="recharge", title=body.title,
        record_date=body.record_date or date.today(),
        platform=body.platform, account=body.account, price=body.price,
        final_price=body.final_price if manual else body.price,
        final_price_manual=manual, notes=body.notes,
    )
    db.add(rec)
    db.flush()
    _recalc_total_cost(db, item)
    db.commit()
    return {"id": rec.id, "final_price": rec.final_price}


@router.put("/recharges/{rec_id}")
def update_recharge(rec_id: int, body: RechargeIn, db: Session = Depends(get_db)):
    rec = db.get(RechargeRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    item = _get_item(db, rec.item_id)
    _ensure_rechargeable(item)
    data = body.model_dump()
    manual = data["final_price"] is not None
    if data["record_date"] is None:
        data.pop("record_date")  # 日期留空保留原值
    for k, v in data.items():
        setattr(rec, k, v)
    rec.final_price_manual = manual
    if not manual:
        rec.final_price = rec.price
    db.flush()  # autoflush=False：先落库再汇总，否则可能读到旧值
    _recalc_total_cost(db, item)
    db.commit()
    return {"ok": True, "final_price": rec.final_price}


@router.delete("/recharges/{rec_id}")
def delete_recharge(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(RechargeRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    item = _get_item(db, rec.item_id)
    db.delete(rec)
    db.flush()  # 先落库再汇总，避免把已删除的记录算进总成本
    _recalc_total_cost(db, item)
    db.commit()
    return {"ok": True}


# ---- 价值记录（时间 + 内容 + 当前价值）----

@router.post("/items/{item_id}/valuations")
def create_valuation(item_id: int, body: ValueRecordIn, db: Session = Depends(get_db)):
    _get_item(db, item_id)
    rec = ValueRecord(
        item_id=item_id, value_date=body.value_date or date.today(),
        value=body.value, notes=body.content,
    )
    db.add(rec)
    db.commit()
    return {"id": rec.id}


@router.put("/valuations/{rec_id}")
def update_valuation(rec_id: int, body: ValueRecordIn, db: Session = Depends(get_db)):
    rec = db.get(ValueRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    rec.value_date = body.value_date or rec.value_date
    rec.value = body.value
    rec.notes = body.content
    db.commit()
    return {"ok": True}


@router.delete("/valuations/{rec_id}")
def delete_valuation(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(ValueRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    db.delete(rec)
    db.commit()
    return {"ok": True}


# ---- 使用记录 ----

@router.post("/items/{item_id}/usages")
def create_usage(item_id: int, body: UsageIn, db: Session = Depends(get_db)):
    item = _get_item(db, item_id)
    today = date.today()
    rec = UsageRecord(
        item_id=item_id, record_date=body.record_date or today,
        display_date=body.display_date or body.record_date or today,
        action=body.action, from_status=body.from_status, to_status=body.to_status,
        count_delta=body.count_delta, notes=body.notes,
    )
    if body.action == "use_count":
        item.use_count = max(0, item.use_count + body.count_delta)
    elif body.action == "status_change":
        if not body.to_status:
            raise HTTPException(400, "状态变更必须指定 to_status")
        if body.to_status not in USER_SETTABLE_STATUSES:
            raise HTTPException(400, "状态不合法")
        if cascade.status_locked(item):
            raise HTTPException(
                400, "该物品是子物品，状态随主物品管理，不可单独修改；如需修改请先解除挂靠")
        # change_status 会自己写一条记录，避免重复
        cascade.change_status(db, item, body.to_status, body.display_date, body.notes,
                              record_date=body.record_date)
        db.commit()
        return {"ok": True}
    db.add(rec)
    db.commit()
    return {"ok": True}


@router.put("/usages/{rec_id}")
def update_usage(rec_id: int, body: UsageIn, db: Session = Depends(get_db)):
    rec = db.get(UsageRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    # 类型不可改：改类型会让 use_count/状态回退口径失真（次数漂移），删除后重建即可
    if body.action and body.action != rec.action:
        raise HTTPException(400, "使用记录类型不可修改，请删除后重新添加")
    # 状态变更记录的状态字段不可改（改了不会同步 item.status，与创建路径不一致）
    if rec.action == "status_change" and body.to_status and body.to_status != rec.to_status:
        raise HTTPException(400, "状态变更记录的状态不可修改，请删除后重新记录")
    old_delta = rec.count_delta
    for k in ("record_date", "display_date", "from_status",
              "to_status", "count_delta", "notes"):
        v = getattr(body, k)
        if v is not None:
            setattr(rec, k, v)
    if rec.action == "use_count":
        item = _get_item(db, rec.item_id)
        item.use_count = max(0, item.use_count - old_delta + rec.count_delta)
    db.commit()
    return {"ok": True}


@router.delete("/usages/{rec_id}")
def delete_usage(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(UsageRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    if rec.action == "use_count":
        item = _get_item(db, rec.item_id)
        item.use_count = max(0, item.use_count - rec.count_delta)
    db.delete(rec)
    db.commit()
    return {"ok": True}
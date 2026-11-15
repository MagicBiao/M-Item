"""购买/充值、售出、使用记录。

- 售出记录创建即把物品置为"售出"（含主/子级联）；子物品禁止直接售出。
- 充值记录（订阅制虚拟物品）增删改后自动汇总 item.total_cost。
- 使用记录 use_count 会同步增减 item.use_count。
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Item, PurchaseRecord, SaleRecord, UsageRecord, ValueRecord
from app.schemas import PurchaseIn, SaleIn, UsageIn, ValueRecordIn
from app.services import cascade, values

router = APIRouter(tags=["records"])


def _get_item(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    return item


def _recalc_total_cost(db: Session, item: Item) -> None:
    if item.virtual_type not in ("onetime", "monthly", "yearly"):
        return
    recs = db.query(PurchaseRecord).filter(
        PurchaseRecord.item_id == item.id, PurchaseRecord.record_type == "recharge"
    ).all()
    total = sum(
        (r.final_price if r.final_price is not None else values.auto_final_price(r)) for r in recs
    )
    item.total_cost = round(total, 2)


# ---- 购买 / 充值 ----

@router.post("/items/{item_id}/purchases")
def create_purchase(item_id: int, body: PurchaseIn, db: Session = Depends(get_db)):
    item = _get_item(db, item_id)
    data = body.model_dump()
    manual = data["final_price"] is not None
    rec = PurchaseRecord(item_id=item_id, final_price_manual=manual, **data)
    if not manual:
        rec.final_price = values.auto_final_price(rec)
    if body.record_date is None:
        rec.record_date = date.today()
    db.add(rec)
    db.flush()
    _recalc_total_cost(db, item)
    db.commit()
    return {"id": rec.id, "final_price": rec.final_price}


@router.put("/purchases/{rec_id}")
def update_purchase(rec_id: int, body: PurchaseIn, db: Session = Depends(get_db)):
    rec = db.get(PurchaseRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    data = body.model_dump()
    rec.final_price_manual = data["final_price"] is not None
    # record_type 不可切换（购买/充值口径不同）；日期留空保留原值
    data.pop("record_type", None)
    if data["record_date"] is None:
        data.pop("record_date")
    for k, v in data.items():
        setattr(rec, k, v)
    if not rec.final_price_manual:
        rec.final_price = values.auto_final_price(rec)
    _recalc_total_cost(db, _get_item(db, rec.item_id))
    db.commit()
    return {"ok": True, "final_price": rec.final_price}


@router.delete("/purchases/{rec_id}")
def delete_purchase(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(PurchaseRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    item = _get_item(db, rec.item_id)
    db.delete(rec)
    _recalc_total_cost(db, item)
    db.commit()
    return {"ok": True}


# ---- 售出 ----

@router.post("/items/{item_id}/sales")
def create_sale(item_id: int, body: SaleIn, db: Session = Depends(get_db)):
    item = _get_item(db, item_id)
    if item.parent_item_id:
        parent = db.get(Item, item.parent_item_id)
        raise HTTPException(
            400, f"该物品是「{parent.name if parent else '主物品'}」的子物品，"
                 f"请在主物品上记录售出，子物品会自动同步状态"
        )
    data = body.model_dump()
    display_date = data.pop("display_date", None)
    manual = data["final_price"] is not None
    if data["is_cod"]:
        data["shipping_fee"] = 0.0  # 到付：运费对方承担
    rec = SaleRecord(item_id=item_id, final_price_manual=manual, **data)
    if rec.sale_date is None:
        rec.sale_date = date.today()
    if not manual:
        rec.final_price = values.sale_final_price(rec)
    db.add(rec)
    db.flush()
    cascade.change_status(db, item, "sold", display_date, notes="售出")
    db.commit()
    return {"id": rec.id, "final_price": rec.final_price}


@router.put("/sales/{rec_id}")
def update_sale(rec_id: int, body: SaleIn, db: Session = Depends(get_db)):
    rec = db.get(SaleRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    data = body.model_dump()
    data.pop("display_date", None)
    if data["sale_date"] is None:
        data.pop("sale_date")  # 日期留空保留原值
    rec.final_price_manual = data["final_price"] is not None
    if data["is_cod"]:
        data["shipping_fee"] = 0.0
    for k, v in data.items():
        setattr(rec, k, v)
    if not rec.final_price_manual:
        rec.final_price = values.sale_final_price(rec)
    db.commit()
    return {"ok": True, "final_price": rec.final_price}


@router.delete("/sales/{rec_id}")
def delete_sale(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(SaleRecord, rec_id)
    if not rec:
        raise HTTPException(404, "记录不存在")
    db.delete(rec)
    db.commit()
    return {"ok": True}


# ---- 使用记录 ----

@router.post("/items/{item_id}/valuations")
def create_valuation(item_id: int, body: ValueRecordIn, db: Session = Depends(get_db)):
    _get_item(db, item_id)
    rec = ValueRecord(
        item_id=item_id, value_date=body.value_date or date.today(),
        value=body.value, notes=body.notes,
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
    rec.notes = body.notes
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
        # change_status 会自己写一条记录，避免重复
        cascade.change_status(db, item, body.to_status, body.display_date, body.notes)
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

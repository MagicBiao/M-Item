"""价值计算服务。

成本基准：取最新一条购买记录的 final_price（未手填则自动算），没有购买记录则用
item.purchase_price。日期基准同理（购买记录日期 > item.purchase_date > 建档日期）。

- daily：日均 = 成本 / (购入 -> 不可用日)天数；仍可用则算到今天
- per_use：次均 = 成本 / 使用次数（使用记录累计）
- subscription：总成本 + 下次续费日
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.models import (
    Item, PurchaseRecord, UsageRecord, ValueRecord, UNAVAILABLE_STATUSES,
)


def today() -> date:
    return date.today()


def auto_final_price(rec: PurchaseRecord) -> float:
    return round(rec.price - rec.discount - rec.rebate - rec.ecards_used + rec.shipping_fee, 2)


def sale_final_price(rec) -> float:
    shipping = 0.0 if rec.is_cod else rec.shipping_fee
    return round(rec.deal_price - rec.commission - shipping - rec.refunded_to_buyer, 2)


def latest_value_record(item_id: int, db: Session) -> "ValueRecord | None":
    return (
        db.query(ValueRecord)
        .filter(ValueRecord.item_id == item_id)
        .order_by(ValueRecord.value_date.desc(), ValueRecord.id.desc())
        .first()
    )


def cost_basis(item: Item, db: Session) -> tuple[float, date | None]:
    """成本基准：最新价值记录优先；否则取最新购买记录的 final_price（未手填则自动算），
    没有购买记录则用 item.purchase_price。日期基准始终取购买链路（价值重估不改变使用时长起点）。"""
    rec = (
        db.query(PurchaseRecord)
        .filter(PurchaseRecord.item_id == item.id, PurchaseRecord.record_type == "purchase")
        .order_by(PurchaseRecord.record_date.desc(), PurchaseRecord.id.desc())
        .first()
    )
    if rec is not None:
        price = rec.final_price if rec.final_price is not None else auto_final_price(rec)
        basis_date = rec.record_date or item.purchase_date
    else:
        price, basis_date = item.purchase_price or 0.0, item.purchase_date

    vr = latest_value_record(item.id, db)
    if vr is not None:
        price = vr.value
    return price or 0.0, basis_date


def cost_map(db: Session, ids: list[int]) -> dict[int, float | None]:
    """批量成本基准（列表/统计用），口径与 cost_basis 一致：
    最新价值记录 > 最新购买记录 final_price > None（缺购买链路时由调用方兜底）。
    返回的 dict 覆盖所有传入 id（无记录的为 None）。"""
    result: dict[int, float | None] = {i: None for i in ids}
    if not ids:
        return result
    seen: set[int] = set()
    vrecs = (
        db.query(ValueRecord)
        .filter(ValueRecord.item_id.in_(ids))
        .order_by(ValueRecord.value_date.desc(), ValueRecord.id.desc())
        .all()
    )
    for r in vrecs:
        if r.item_id not in seen:
            seen.add(r.item_id)
            result[r.item_id] = r.value
    rows = (
        db.query(PurchaseRecord)
        .filter(PurchaseRecord.item_id.in_(ids), PurchaseRecord.record_type == "purchase")
        .order_by(PurchaseRecord.record_date.desc(), PurchaseRecord.id.desc())
        .all()
    )
    for rec in rows:
        if rec.item_id not in seen:
            seen.add(rec.item_id)
            result[rec.item_id] = (
                rec.final_price if rec.final_price is not None else auto_final_price(rec)
            )
    return result


def effective_cost_map(db: Session, items: list[Item]) -> dict[int, float]:
    """批量"当前价值"（总览统计用）：cost_map 结果兜底
    虚拟单次/包月/包年的充值汇总总成本，最后落到 item.purchase_price。"""
    costs = cost_map(db, [i.id for i in items])
    result: dict[int, float] = {}
    for it in items:
        c = costs.get(it.id)
        if c is None:
            if it.item_type == "virtual" and it.virtual_type in ("onetime", "monthly", "yearly"):
                c = it.total_cost or 0.0
            else:
                c = it.purchase_price or 0.0
        result[it.id] = c
    return result


def first_unavailable_date(item: Item, db: Session) -> date | None:
    rec = (
        db.query(UsageRecord)
        .filter(
            UsageRecord.item_id == item.id,
            UsageRecord.action == "status_change",
            UsageRecord.to_status.in_(UNAVAILABLE_STATUSES),
        )
        .order_by(UsageRecord.display_date.asc(), UsageRecord.id.asc())
        .first()
    )
    return rec.display_date if rec else None


def _days_in_month(y: int, m: int) -> int:
    if m == 2:
        leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
        return 29 if leap else 28
    return [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]


def _add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    return date(y, m, min(d.day, _days_in_month(y, m)))


def next_renewal(item: Item) -> date | None:
    """虚拟物品提醒日（仅限在用状态，由调用方过滤）。

    - 单次（onetime）：返回到期日期（可能已过期，用于到期提醒）
    - 包月/包年：基于开始日期（缺省用购买日期）推进到下一个整月/整年提醒日
    """
    if item.item_type != "virtual":
        return None
    if item.virtual_type == "onetime":
        return item.renew_start_date
    if item.virtual_type in ("monthly", "yearly"):
        start = item.renew_start_date or item.purchase_date
        if not start:
            return None
        t = today()
        if start > t:
            return start
        step = 1 if item.virtual_type == "monthly" else 12
        m0 = (t.year - start.year) * 12 + (t.month - start.month)
        boundaries = m0 // step
        last = _add_months(start, boundaries * step)
        total = boundaries * step if last >= t else (boundaries + 1) * step
        return _add_months(start, total)
    return None


def effective_cost_of(item: Item, db: Session) -> float:
    """物品当前价值：最新价值记录优先；否则单次/包月/包年用总成本，永久/实物走购买链路。"""
    vr = latest_value_record(item.id, db)
    if vr is not None:
        return vr.value
    if item.virtual_type in ("onetime", "monthly", "yearly"):
        return item.total_cost or 0.0
    cost, _ = cost_basis(item, db)
    return cost


def compute_value(item: Item, db: Session) -> dict:
    """物品详情/列表共用的价值计算结果。"""
    if item.item_type == "virtual":
        # 虚拟物品：单次/包月附带提醒日
        nxt = next_renewal(item)
        return {
            "method": item.virtual_type or "permanent",
            "cost": round(effective_cost_of(item, db), 2), "daily_price": None,
            "per_use_price": None, "use_count": item.use_count, "days": None,
            "next_renewal": nxt.isoformat() if nxt else None,
            "next_renewal_days": (nxt - today()).days if nxt else None,
        }

    cost, basis_date = cost_basis(item, db)
    result = {
        "method": item.pricing_method, "cost": round(cost, 2),
        "daily_price": None, "per_use_price": None, "days": None,
        "use_count": item.use_count,
        "next_renewal": None, "next_renewal_days": None,
    }
    if item.pricing_method == "daily" and basis_date:
        end = first_unavailable_date(item, db) or today()
        if end < basis_date:
            end = basis_date
        days = max((end - basis_date).days + 1, 1)
        result["days"] = days
        result["daily_price"] = round(cost / days, 4)
    elif item.pricing_method == "per_use" and item.use_count > 0 and cost:
        result["per_use_price"] = round(cost / item.use_count, 4)
    return result


def recent_usage(db: Session, limit: int = 10):
    return (
        db.query(UsageRecord)
        .order_by(UsageRecord.record_date.desc(), UsageRecord.id.desc())
        .limit(limit)
        .all()
    )


def asset_items(db: Session):
    """参与资产总值统计的物品（未售出、未报废）。"""
    return db.query(Item).filter(~Item.status.in_(["sold", "scrapped"])).all()


def days_label(days: int | None) -> str:
    if days is None:
        return "—"
    return f"{days} 天"

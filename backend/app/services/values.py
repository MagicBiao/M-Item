"""价值计算服务（v1.2 口径）。

- **最终价（初始价值）**：物品上直接维护——
  最终价 = 价格 − 优惠 − 返利 + 运费（到付时运费为自付成本；非到付不计）
  手动填写过则用填写值（final_price_manual=True）。
- **当前价值**：最新一条价值记录的价格；没有记录时 = 最终价。
  虚拟单次/包月/包年没有价格时回落到充值汇总的总成本。
- **涨跌**：当前价值 − 最终价（正数=涨，负数=跌，0=不变）。
- **日均/次均**：成本基准用最终价（不是当前市场价值），日期基准用购买日期。
- **订阅**：总成本来自充值记录（可编辑），下次续费日按周期推进。
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import Item, RechargeRecord, UsageRecord, ValueRecord, UNAVAILABLE_STATUSES


def today() -> date:
    return date.today()


def auto_final_price(item: Item) -> float:
    """价格 − 优惠 − 返利 + 运费（仅到付时计入运费）。"""
    shipping = (item.shipping_fee or 0.0) if item.is_cod else 0.0
    return round(
        (item.purchase_price or 0.0)
        - (item.discount or 0.0)
        - (item.rebate or 0.0)
        + shipping, 2)


def final_price(item: Item) -> float:
    """最终价（初始价值）：手动值优先，否则自动计算。"""
    if item.final_price is not None:
        return round(item.final_price, 2)
    return auto_final_price(item)


def latest_value_record(item_id: int, db: Session) -> "ValueRecord | None":
    return (
        db.query(ValueRecord)
        .filter(ValueRecord.item_id == item_id)
        .order_by(ValueRecord.value_date.desc(), ValueRecord.id.desc())
        .first()
    )


def current_value(item: Item, db: Session) -> float:
    """当前价值 = 最新一条价值记录的价格；无记录时用最终价（虚拟订阅回落到总成本）。"""
    vr = latest_value_record(item.id, db)
    if vr is not None:
        return round(vr.value, 2)
    initial = final_price(item)
    if initial == 0 and item.item_type == "virtual" and \
            item.virtual_type in ("onetime", "monthly", "yearly"):
        return round(item.total_cost or 0.0, 2)
    return initial


def value_delta(item: Item, db: Session) -> float:
    """当前价值相对初始价值（最终价）的增减；0 表示无变化。"""
    return round(current_value(item, db) - final_price(item), 2)


def virtual_price_map(db: Session, ids: list[int]) -> dict[int, dict]:
    """包月 → 月均花费（元/月），包年 → 年均（元/年），单次 → 次均花费（元/次）。
    月/年按日历周期计算（首次充值日 → 今天的自然月/自然年数），与总成本的充值口径对应。"""
    if not ids:
        return {}
    recs = (
        db.query(RechargeRecord)
        .filter(RechargeRecord.item_id.in_(ids))
        .order_by(RechargeRecord.record_date.asc(), RechargeRecord.id.asc())
        .all()
    )
    agg: dict[int, dict] = {}
    for r in recs:
        a = agg.setdefault(r.item_id, {"total": 0.0, "count": 0, "first": None})
        a["total"] += r.final_price if r.final_price is not None else r.price
        a["count"] += 1
        if r.record_date and (a["first"] is None or r.record_date < a["first"]):
            a["first"] = r.record_date

    vtypes = {i.id: i.virtual_type for i in db.query(Item).filter(
        Item.id.in_(agg.keys())).all()} if agg else {}
    today_ = today()
    result: dict[int, dict] = {}
    for iid, a in agg.items():
        first = a["first"]
        if vtypes.get(iid) in ("monthly", "yearly") and first:
            # 经历的自然月数：同月内按 1 个月计（如 3/2 → 3/15 = 1 个月）
            months = (today_.year - first.year) * 12 + (today_.month - first.month) + 1
            if vtypes.get(iid) == "monthly":
                result[iid] = {"value": round(a["total"] / max(1, months), 2), "unit": "/月"}
            else:
                years = today_.year - first.year + 1
                result[iid] = {"value": round(a["total"] / max(1, years), 2), "unit": "/年"}
        elif vtypes.get(iid) == "onetime":
            result[iid] = {"value": round(a["total"] / max(a["count"], 1), 2), "unit": "/次"}
    return result


def value_map(db: Session, ids: list[int]) -> dict[int, float]:
    """批量当前价值（最新价值记录 > 最终价），覆盖所有传入 id。"""
    result: dict[int, float] = {}
    if not ids:
        return result
    items = db.query(Item).filter(Item.id.in_(ids)).all()
    return current_value_map(db, items) if items else result


def current_value_map(db: Session, items: list[Item]) -> dict[int, float]:
    """批量当前价值：价值记录 > 最终价 > 虚拟订阅总成本。统计口径统一走这里。"""
    result: dict[int, float] = {}
    ids = [i.id for i in items]
    if not ids:
        return result
    seen: set[int] = set()
    recs = (
        db.query(ValueRecord)
        .filter(ValueRecord.item_id.in_(ids))
        .order_by(ValueRecord.value_date.desc(), ValueRecord.id.desc())
        .all()
    )
    for r in recs:
        if r.item_id not in seen:
            seen.add(r.item_id)
            result[r.item_id] = round(r.value, 2)
    for it in items:
        if it.id in result:
            continue
        initial = final_price(it)
        if initial == 0 and it.item_type == "virtual" and \
                it.virtual_type in ("onetime", "monthly", "yearly"):
            initial = round(it.total_cost or 0.0, 2)
        result[it.id] = initial
    return result


def delta_map(db: Session, items: list[Item]) -> dict[int, float]:
    """批量涨跌 = 当前价值 − 最终价。"""
    current = current_value_map(db, items)
    return {it.id: round(current[it.id] - final_price(it), 2) for it in items}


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


def compute_value(item: Item, db: Session) -> dict:
    """物品详情/列表共用的价值计算结果。

    返回：最终价（初始价值）、当前价值、涨跌、日均/次均、续费提醒。
    """
    initial = final_price(item)
    current = current_value(item, db)
    delta = round(current - initial, 2)
    result = {
        "method": item.virtual_type if item.item_type == "virtual" else item.pricing_method,
        "initial_value": initial,
        "current_value": current,
        "delta": delta,
        "daily_price": None,
        "per_use_price": None,
        "use_count": item.use_count,
        "days": None,
        "next_renewal": None,
        "next_renewal_days": None,
    }
    if item.item_type == "virtual":
        nxt = next_renewal(item)
        result["next_renewal"] = nxt.isoformat() if nxt else None
        result["next_renewal_days"] = (nxt - today()).days if nxt else None
        return result

    basis_date = item.purchase_date
    cost = initial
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
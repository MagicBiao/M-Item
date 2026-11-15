"""values.py 纯逻辑与价值计算规则测试（核心资产）。"""
from datetime import date, timedelta

from app.models import Item, PurchaseRecord, UsageRecord, ValueRecord
from app.services import values


# ---- 月末截断 ----

def test_add_months_month_end_truncation():
    assert values._add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert values._add_months(date(2026, 1, 31), 2) == date(2026, 3, 31)
    assert values._add_months(date(2025, 1, 31), 1) == date(2025, 2, 28)  # 平年
    assert values._add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)  # 闰年
    assert values._add_months(date(2026, 3, 15), 12) == date(2027, 3, 15)


def test_add_months_year_boundary():
    assert values._add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)


# ---- 续费提醒日 ----

def _item(**kw):
    base = dict(item_type="virtual", virtual_type="monthly", status="in_use")
    base.update(kw)
    return Item(name="测试", **base)


def test_next_renewal_onetime_returns_expiry():
    it = _item(virtual_type="onetime", renew_start_date=date(2026, 12, 1))
    assert values.next_renewal(it) == date(2026, 12, 1)


def test_next_renewal_monthly_periodic():
    start = date.today() - timedelta(days=45)
    it = _item(virtual_type="monthly", renew_start_date=start)
    nxt = values.next_renewal(it)
    assert nxt is not None and nxt > date.today()
    # 与开始日"日-日"对齐（允许月末截断）
    assert nxt.day == min(start.day, values._days_in_month(nxt.year, nxt.month))


def test_next_renewal_yearly_periodic():
    start = date.today() - timedelta(days=500)
    it = _item(virtual_type="yearly", renew_start_date=start)
    nxt = values.next_renewal(it)
    assert nxt is not None and nxt > date.today()
    assert (nxt - start).days % 365 < 366  # 接近整年


def test_next_renewal_future_start_returns_start():
    start = date.today() + timedelta(days=10)
    it = _item(renew_start_date=start)
    assert values.next_renewal(it) == start


def test_next_renewal_permanent_and_physical():
    assert values.next_renewal(_item(virtual_type="permanent")) is None
    assert values.next_renewal(Item(name="实物", item_type="physical")) is None


def test_next_renewal_fallback_to_purchase_date():
    start = date.today() - timedelta(days=40)
    it = _item(renew_start_date=None, purchase_date=start)
    assert values.next_renewal(it) is not None


# ---- 价值基准 ----

def test_cost_basis_purchase_record_final_price(db):
    it = Item(name="A", purchase_price=100.0)
    db.add(it)
    db.flush()
    db.add(PurchaseRecord(item_id=it.id, record_type="purchase", price=9000,
                          discount=500, rebate=100, ecards_used=200, shipping_fee=20,
                          final_price=9220, record_date=date(2025, 1, 1)))
    db.flush()
    cost, basis = values.cost_basis(it, db)
    assert cost == 9220 and basis == date(2025, 1, 1)


def test_cost_basis_auto_final_price_when_not_manual(db):
    it = Item(name="A")
    db.add(it)
    db.flush()
    db.add(PurchaseRecord(item_id=it.id, record_type="purchase", price=1000,
                          discount=100, rebate=0, ecards_used=0, shipping_fee=10,
                          record_date=date(2025, 1, 1)))
    db.flush()
    cost, _ = values.cost_basis(it, db)
    assert cost == 910  # 自动计算 1000-100+10


def test_cost_basis_value_record_wins(db):
    it = Item(name="A", purchase_price=9000)
    db.add(it)
    db.flush()
    db.add(PurchaseRecord(item_id=it.id, record_type="purchase", price=9000,
                          record_date=date(2025, 1, 1), final_price=9000))
    db.add(ValueRecord(item_id=it.id, value_date=date(2026, 6, 1), value=6800, notes="贬值"))
    db.flush()
    cost, basis = values.cost_basis(it, db)
    assert cost == 6800
    assert basis == date(2025, 1, 1)  # 日期基准仍取购买链路（价值重估不改变使用时长起点）


def test_cost_basis_fallback_to_purchase_price(db):
    it = Item(name="A", purchase_price=399, purchase_date=date(2025, 6, 1))
    db.add(it)
    db.flush()
    cost, basis = values.cost_basis(it, db)
    assert cost == 399 and basis == date(2025, 6, 1)


def test_cost_map_matches_cost_basis(db):
    it1 = Item(name="A", purchase_price=100)
    it2 = Item(name="B", purchase_price=200)
    db.add_all([it1, it2])
    db.flush()
    db.add(ValueRecord(item_id=it1.id, value_date=date(2026, 1, 1), value=88))
    db.flush()
    m = values.cost_map(db, [it1.id, it2.id])
    assert m[it1.id] == 88 and m[it2.id] is None  # 无购买链路 → None，由调用方兜底


def test_effective_cost_map_virtual_fallback(db):
    sub = Item(name="订阅", item_type="virtual", virtual_type="monthly", total_cost=190)
    key = Item(name="Key", item_type="virtual", virtual_type="permanent", purchase_price=399)
    db.add_all([sub, key])
    db.flush()
    m = values.effective_cost_map(db, [sub, key])
    assert m[sub.id] == 190 and m[key.id] == 399


# ---- 日均 / 次均 ----

def test_compute_value_daily(db):
    it = Item(name="A", purchase_date=date(2025, 1, 1), purchase_price=1000,
              pricing_method="daily", item_type="physical")
    db.add(it)
    db.flush()
    db.add(UsageRecord(item_id=it.id, record_date=date(2025, 6, 1), display_date=date(2025, 6, 1),
                       action="status_change", from_status="in_use", to_status="fault"))
    db.flush()
    r = values.compute_value(it, db)
    assert r["days"] == 152  # 1/1 -> 6/1 含首尾
    assert abs(r["daily_price"] - 1000 / 152) < 1e-4


def test_compute_value_daily_runs_to_today_when_available(db):
    it = Item(name="A", purchase_date=date(2025, 1, 1), purchase_price=365,
              pricing_method="daily", item_type="physical")
    db.add(it)
    db.flush()
    r = values.compute_value(it, db)
    assert r["days"] >= 300  # 至今仍在使用
    assert r["daily_price"] > 0


def test_compute_value_per_use(db):
    it = Item(name="A", purchase_price=200, pricing_method="per_use", use_count=8)
    db.add(it)
    db.flush()
    r = values.compute_value(it, db)
    assert r["per_use_price"] == 25.0


def test_compute_value_virtual_uses_total_cost(db):
    it = Item(name="订阅", item_type="virtual", virtual_type="monthly", total_cost=190,
              renew_start_date=date.today() - timedelta(days=45))
    db.add(it)
    db.flush()
    r = values.compute_value(it, db)
    assert r["cost"] == 190 and r["next_renewal"] is not None


# ---- 售出最终价 ----

def test_sale_final_price_cod_shipping_zero():
    from app.models import SaleRecord
    rec = SaleRecord(deal_price=1000, commission=50, is_cod=True, shipping_fee=12,
                     refunded_to_buyer=30)
    assert values.sale_final_price(rec) == 920  # 到付运费不计
    rec2 = SaleRecord(deal_price=1000, commission=50, is_cod=False, shipping_fee=12,
                      refunded_to_buyer=0)
    assert values.sale_final_price(rec2) == 938

"""values.py 纯逻辑与价值计算规则测试（核心资产）。"""
from datetime import date, timedelta

from app.models import Item, UsageRecord, ValueRecord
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


# ---- 最终价（初始价值）----

def test_auto_final_price_includes_cod_shipping_only():
    it = Item(name="A", purchase_price=1000, discount=100, rebate=50,
              is_cod=True, shipping_fee=20)
    assert values.auto_final_price(it) == 870  # 1000-100-50+20
    it.is_cod = False
    assert values.auto_final_price(it) == 850  # 非到付不计运费


def test_final_price_manual_wins():
    it = Item(name="A", purchase_price=1000, final_price=888, final_price_manual=True)
    assert values.final_price(it) == 888


def test_final_price_falls_back_to_auto():
    it = Item(name="A", purchase_price=500, discount=20)
    assert it.final_price is None
    assert values.final_price(it) == 480


# ---- 当前价值与涨跌 ----

def test_current_value_latest_record_wins(db):
    it = Item(name="A", purchase_price=300, final_price_manual=False)
    db.add(it)
    db.flush()
    db.add(ValueRecord(item_id=it.id, value_date=date(2026, 1, 1), value=320, notes="市场价"))
    db.add(ValueRecord(item_id=it.id, value_date=date(2026, 6, 1), value=270, notes="降价"))
    db.flush()
    assert values.current_value(it, db) == 270
    assert values.value_delta(it, db) == -30


def test_current_value_fallback_to_final_price(db):
    it = Item(name="A", purchase_price=300)
    db.add(it)
    db.flush()
    assert values.current_value(it, db) == 300
    assert values.value_delta(it, db) == 0


def test_current_value_map_batch(db):
    a = Item(name="A", purchase_price=100)
    b = Item(name="B", purchase_price=200)
    sub = Item(name="订阅", item_type="virtual", virtual_type="monthly", total_cost=190)
    key = Item(name="Key", item_type="virtual", virtual_type="permanent", purchase_price=399)
    db.add_all([a, b, sub, key])
    db.flush()
    db.add(ValueRecord(item_id=a.id, value_date=date(2026, 1, 1), value=88))
    db.flush()
    m = values.current_value_map(db, [a, b, sub, key])
    assert m[a.id] == 88
    assert m[b.id] == 200
    assert m[sub.id] == 190  # 无价格时回落充值汇总总成本
    assert m[key.id] == 399


# ---- 日均 / 次均 ----

def test_compute_value_daily(db):
    it = Item(name="A", purchase_date=date(2025, 1, 1), purchase_price=1125,
              discount=125, pricing_method="daily", item_type="physical")
    db.add(it)
    db.flush()
    db.add(UsageRecord(item_id=it.id, record_date=date(2025, 6, 1), display_date=date(2025, 6, 1),
                       action="status_change", from_status="in_use", to_status="fault"))
    db.flush()
    r = values.compute_value(it, db)
    assert r["initial_value"] == 1000  # 最终价（1125-125）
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


def test_compute_value_virtual_reports_current_and_delta(db):
    it = Item(name="订阅", item_type="virtual", virtual_type="monthly", total_cost=190,
              renew_start_date=date.today() - timedelta(days=45))
    db.add(it)
    db.flush()
    r = values.compute_value(it, db)
    assert r["current_value"] == 190 and r["next_renewal"] is not None

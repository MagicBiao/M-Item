"""migrations.py 数据修复迁移测试（直接对临时库提交后验证）。"""
import sqlite3
from datetime import date

from app.core.database import SessionLocal, engine
from app.core.database import Base
from app.core.migrations import run_migrations
from app.models import Item, RechargeRecord, UsageRecord, ValueRecord

Base.metadata.create_all(bind=engine)


def test_fix_from_status_backfills_previous_status():
    s = SessionLocal()
    it = Item(name="迁移修复物品", status="idle")
    s.add(it)
    s.flush()
    # 旧 bug 签名：from_status 恒等于 to_status（真实经历了 in_use→lent→idle）
    s.add(UsageRecord(item_id=it.id, record_date=date(2025, 1, 1), display_date=date(2025, 1, 1),
                      action="status_change", from_status="lent", to_status="lent"))
    s.add(UsageRecord(item_id=it.id, record_date=date(2025, 2, 1), display_date=date(2025, 2, 1),
                      action="status_change", from_status="idle", to_status="idle"))
    s.commit()

    run_migrations(engine)

    s.expire_all()
    recs = s.query(UsageRecord).filter(UsageRecord.item_id == it.id)\
        .order_by(UsageRecord.id).all()
    assert (recs[0].from_status, recs[0].to_status) == ("in_use", "lent")  # 首条回填 in_use
    assert (recs[1].from_status, recs[1].to_status) == ("lent", "idle")    # 用前一条 to_status 回填

    # 幂等：再跑一次不再改动
    run_migrations(engine)
    s.expire_all()
    recs2 = s.query(UsageRecord).filter(UsageRecord.item_id == it.id)\
        .order_by(UsageRecord.id).all()
    assert [(r.from_status, r.to_status) for r in recs2] == \
        [("in_use", "lent"), ("lent", "idle")]
    s.close()


def test_clean_dangling_refs():
    s = SessionLocal()
    it = Item(name="悬空清理物品")
    s.add(it)
    s.commit()
    item_id = it.id
    s.close()

    # 用绕过外键的裸连接注入历史遗留的悬空数据（外键开启后 ORM 已造不出来）
    raw = sqlite3.connect(engine.url.database)
    raw.execute("PRAGMA foreign_keys=OFF")
    raw.execute("INSERT INTO item_tags (item_id, tag_id) VALUES (?, 999999)", (item_id,))
    raw.execute("INSERT INTO image_refs (image_id, ref_type, ref_id) VALUES (999999, 'item_photo', ?)",
                (item_id,))
    raw.commit()
    raw.close()

    run_migrations(engine)

    s = SessionLocal()
    left_tags = s.connection().exec_driver_sql(
        "SELECT count(*) FROM item_tags WHERE tag_id=999999").scalar()
    left_refs = s.connection().exec_driver_sql(
        "SELECT count(*) FROM image_refs WHERE image_id=999999").scalar()
    assert left_tags == 0 and left_refs == 0
    s.close()


def test_migrate_purchase_records_to_item_fields():
    """旧购买记录迁移：价格字段落到 items，最终价保留旧口径，购买行删除。"""
    s = SessionLocal()
    it = Item(name="购买记录迁移")
    s.add(it)
    s.commit()
    item_id = it.id
    s.close()

    raw = sqlite3.connect(engine.url.database)
    raw.execute(
        "INSERT INTO purchase_records (item_id, record_type, record_date, price, discount, "
        "rebate, ecards_used, is_cod, shipping_fee, final_price, final_price_manual, notes) "
        "VALUES (?, 'purchase', '2025-01-02', 1000, 100, 50, 30, 0, 20, NULL, 0, '旧记录')",
        (item_id,),
    )
    raw.commit()
    raw.close()

    run_migrations(engine)

    s = SessionLocal()
    s.expire_all()
    it = s.get(Item, item_id)
    assert it.purchase_price == 1000
    assert it.discount == 100 and it.rebate == 50
    assert it.is_cod is False and it.shipping_fee == 20
    # 旧口径 1000-100-50-30+20=840，与新口径 1000-100-50+0=850 不同 → 按手动最终价保留
    assert it.final_price == 840 and it.final_price_manual is True
    assert s.query(RechargeRecord).filter(
        RechargeRecord.item_id == item_id, RechargeRecord.record_type == "purchase").count() == 0
    s.close()


def test_migrate_sale_records_to_value_records():
    """旧售出记录迁移：转成「时间 + 内容 + 价格」价值记录后删除售出行。"""
    s = SessionLocal()
    it = Item(name="售出记录迁移", purchase_price=1000)
    s.add(it)
    s.commit()
    item_id = it.id
    s.close()

    raw = sqlite3.connect(engine.url.database)
    raw.execute(
        "CREATE TABLE IF NOT EXISTS sale_records ("
        "id INTEGER PRIMARY KEY, item_id INTEGER, sale_date DATE, channel VARCHAR(100), "
        "account VARCHAR(100), buyer_info TEXT DEFAULT '', deal_price FLOAT, "
        "is_cod BOOLEAN, shipping_fee FLOAT, commission FLOAT, refunded_to_buyer FLOAT, "
        "has_dispute BOOLEAN, final_price FLOAT, final_price_manual BOOLEAN, "
        "notes TEXT DEFAULT '', archived BOOLEAN DEFAULT 0, created_at DATETIME)"
    )
    raw.execute(
        "INSERT INTO sale_records (item_id, sale_date, channel, account, deal_price, "
        "is_cod, shipping_fee, commission, refunded_to_buyer, final_price, notes) "
        "VALUES (?, '2026-03-01', '闲鱼', 'main', 1200, 0, 10, 60, 0, NULL, '出闲鱼')",
        (item_id,),
    )
    raw.commit()
    raw.close()

    run_migrations(engine)

    s = SessionLocal()
    rec = s.query(ValueRecord).filter(ValueRecord.item_id == item_id).first()
    assert rec is not None
    assert rec.value == 1130  # 1200-60-10
    assert rec.value_date.isoformat() == "2026-03-01"
    assert "闲鱼" in rec.notes and "出闲鱼" in rec.notes
    left = s.connection().exec_driver_sql(
        "SELECT count(*) FROM sale_records").scalar()
    assert left == 0
    s.close()

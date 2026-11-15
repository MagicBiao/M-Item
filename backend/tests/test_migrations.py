"""migrations.py 数据修复迁移测试（直接对临时库提交后验证）。"""
import sqlite3
from datetime import date

from app.core.database import SessionLocal, engine
from app.core.database import Base
from app.core.migrations import run_migrations
from app.models import Item, UsageRecord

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

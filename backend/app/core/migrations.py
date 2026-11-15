"""幂等数据迁移（唯一入口）：进程启动与恢复备份后都调用 run_migrations。

历史上分散在 main.py 启动逻辑与 settings 恢复逻辑两处，导致"恢复旧备份缺列"
（恢复后只 create_all 建新表、不补旧表缺列）。收敛为一个函数后两条路径一致。

说明：各迁移均为幂等语句，带结果守卫的修复只在发现坏数据时执行，因此
不引入 schema_version 表也不会有重复执行成本（v2 审阅 #7 的轻量取舍）。

已合入的迁移（按加入顺序，全部幂等）：
1. 虚拟类型旧值迁移：buyout → permanent、subscription → monthly
2. images 表补 is_system 列（系统图片保护）
3. 历史数据修复：状态变更记录的 from_status 恒等于 to_status（v1 前 bug 所致），
   按物品维度用前一条记录的 to_status 回填（首条回填 in_use）
4. 悬空数据清理：外键开启前遗留的孤儿 item_tags / image_refs / todos.item_id
   （外键开启后不会再产生，此条只清理历史存量）
"""
from sqlalchemy import text
from sqlalchemy.engine import Engine


def run_migrations(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("UPDATE items SET virtual_type='permanent' WHERE virtual_type='buyout'"))
        conn.execute(text(
            "UPDATE items SET virtual_type='monthly', renew_cycle='month' WHERE virtual_type='subscription'"
        ))
        # images 表补充 is_system 列（旧库升级，幂等）
        cols = conn.execute(text("PRAGMA table_info(images)")).fetchall()
        if cols and not any(c[1] == "is_system" for c in cols):
            conn.execute(text("ALTER TABLE images ADD COLUMN is_system BOOLEAN DEFAULT 0"))

        _fix_from_status(conn)
        _clean_dangling_refs(conn)


def _fix_from_status(conn) -> None:
    """修复历史 bug 写坏的状态记录：from_status 为 NULL 或恒等于 to_status 的记录，
    用同物品前一条状态记录的 to_status 回填（首条回填 in_use）。

    正常记录不可能 from == to（change_status 对同状态变更有早退守卫），
    因此 from == to 是旧 bug 的准确签名；修复后的记录不再满足签名，天然幂等。
    """
    bad = conn.execute(text(
        "SELECT count(*) FROM usage_records "
        "WHERE action='status_change' AND (from_status IS NULL OR from_status = to_status)"
    )).scalar()
    if not bad:
        return
    rows = conn.execute(text(
        "SELECT id, item_id, from_status, to_status FROM usage_records "
        "WHERE action='status_change' ORDER BY item_id, id"
    )).fetchall()
    prev_to: dict[int, str] = {}
    fixes = []
    for rid, iid, from_status, to_status in rows:
        if from_status is None or from_status == to_status:
            fixes.append((prev_to.get(iid, "in_use"), rid))
        prev_to[iid] = to_status
    for from_status, rid in fixes:
        conn.execute(text("UPDATE usage_records SET from_status=:fs WHERE id=:rid"),
                     {"fs": from_status, "rid": rid})


def _clean_dangling_refs(conn) -> None:
    """清理外键开启前遗留的悬空数据（幂等：开启后不会再产生）。"""
    conn.execute(text(
        "DELETE FROM item_tags WHERE item_id NOT IN (SELECT id FROM items) "
        "OR tag_id NOT IN (SELECT id FROM tags)"
    ))
    conn.execute(text("DELETE FROM image_refs WHERE image_id NOT IN (SELECT id FROM images)"))
    conn.execute(text(
        "DELETE FROM image_refs WHERE ref_type LIKE 'item_%' AND ref_id NOT IN (SELECT id FROM items)"
    ))
    conn.execute(text(
        "DELETE FROM image_refs WHERE ref_type='category_icon' AND ref_id NOT IN (SELECT id FROM categories)"
    ))
    conn.execute(text(
        "DELETE FROM image_refs WHERE ref_type='location_image' AND ref_id NOT IN (SELECT id FROM locations)"
    ))
    conn.execute(text(
        "DELETE FROM image_refs WHERE ref_type='plan_attachment' AND ref_id NOT IN (SELECT id FROM plans)"
    ))
    conn.execute(text(
        "UPDATE todos SET item_id=NULL WHERE item_id IS NOT NULL AND item_id NOT IN (SELECT id FROM items)"
    ))

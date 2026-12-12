"""幂等数据迁移（唯一入口）：进程启动与恢复备份后都调用 run_migrations。

历史上分散在 main.py 启动逻辑与 settings 恢复逻辑两处，导致"恢复旧备份缺列"
（恢复后只 create_all 建新表、不补旧表缺列）。收敛为一个函数后两条路径一致。

说明：各迁移均为幂等语句，带结果守卫的修复只在发现坏数据时执行，因此
不引入 schema_version 表也不会有重复执行成本（v2 审阅 #7 的轻量取舍）。

已合入的迁移（按加入顺序，全部幂等）：
1. 虚拟类型旧值迁移：buyout → permanent、subscription → monthly
2. images 表补 is_system 列（系统图片保护）
3. 历史数据修复：状态变更记录的 from_status 恒等于 to_status（v1 前 bug 所致），
   按物品维度用前一条记录的 to_status 回填（首条回填 idle）
4. 悬空数据清理：外键开启前遗留的孤儿 item_tags / image_refs / todos.item_id
   （外键开启后不会再产生，此条只清理历史存量）
5. 子物品状态归一：被挂靠的物品状态统一为 child（子物品），售出状态保留
6. 计划功能下线：清理 plan_attachment 图片引用（历史计划数据表保留，不再读写）
7. items 补价格构成列（优惠/返利/到付/运费/最终价/型号）
8. 购买记录并入物品：每个物品取最新一条 purchase 记录，迁移到 items 价格字段后删除
9. 售出记录并入价值记录：每条售出记录转成一条价值记录（时间+内容+价格）后删除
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
        _normalize_child_status(conn)
        _drop_plan_attachment_refs(conn)
        _add_item_price_columns(conn)
        _migrate_purchase_records(conn)
        _migrate_sale_records(conn)


def _fix_from_status(conn) -> None:
    """修复历史 bug 写坏的状态记录：from_status 为 NULL 或恒等于 to_status 的记录，
    用同物品前一条状态记录的 to_status 回填（首条按旧版本默认值 in_use 回填）。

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
        "UPDATE todos SET item_id=NULL WHERE item_id IS NOT NULL AND item_id NOT IN (SELECT id FROM items)"
    ))


def _normalize_child_status(conn) -> None:
    """被挂靠物品的状态统一为 child（子物品）；已随主物品售出的保留 sold。

    幂等：归一后不再满足 WHERE 条件，重复执行无副作用。
    """
    conn.execute(text(
        "UPDATE items SET status='child' "
        "WHERE parent_item_id IS NOT NULL AND status NOT IN ('child', 'sold')"
    ))


def _drop_plan_attachment_refs(conn) -> None:
    """计划功能已下线：计划附件引用不再有任何目标，删除后图片回到图库可清理。"""
    conn.execute(text("DELETE FROM image_refs WHERE ref_type='plan_attachment'"))


def _add_item_price_columns(conn) -> None:
    """items 补价格构成列（旧库升级，幂等）。新库由 create_all 直接建好。"""
    cols = {c[1] for c in conn.execute(text("PRAGMA table_info(items)")).fetchall()}
    additions = {
        "discount": "FLOAT DEFAULT 0",
        "rebate": "FLOAT DEFAULT 0",
        "is_cod": "BOOLEAN DEFAULT 0",
        "shipping_fee": "FLOAT DEFAULT 0",
        "final_price": "FLOAT",
        "final_price_manual": "BOOLEAN DEFAULT 0",
        "model": "VARCHAR(200)",
    }
    for name, ddl in additions.items():
        if name not in cols:
            conn.execute(text(f"ALTER TABLE items ADD COLUMN {name} {ddl}"))


def _money(value) -> float:
    return round(float(value or 0), 2)


def _migrate_purchase_records(conn) -> None:
    """购买记录并入物品价格字段（v1.2）。

    每个物品取最新一条 purchase 记录，写入 items：
      purchase_date / purchase_price / discount / rebate / is_cod / shipping_fee
      final_price：旧口径与新口径算出不同时按手动值保留，否则留空自动计算。
    迁移完成后删除 purchase 类型行（充值记录保留），因此天然幂等。
    """
    rows = conn.execute(text(
        "SELECT item_id, record_date, price, discount, rebate, ecards_used, is_cod, "
        "shipping_fee, final_price, final_price_manual "
        "FROM purchase_records WHERE record_type='purchase' "
        "ORDER BY item_id, record_date, id"
    )).fetchall()
    if not rows:
        return
    latest: dict[int, tuple] = {}
    for row in rows:
        latest[row[0]] = row  # 同一物品后者覆盖前者 = 最新
    for item_id, record_date, price, discount, rebate, ecards_used, is_cod, \
            shipping_fee, final_price, final_price_manual in latest.values():
        price = _money(price)
        discount = _money(discount)
        rebate = _money(rebate)
        ecards = _money(ecards_used)
        shipping = _money(shipping_fee)
        cod = bool(is_cod)
        # 旧口径：价 − 优惠 − 返利 − e卡 + 运费（到付也计入）
        legacy_final = _money(final_price) if final_price is not None else \
            round(price - discount - rebate - ecards + shipping, 2)
        # 新口径：价 − 优惠 − 返利 + 到付运费
        new_auto = round(price - discount - rebate + (shipping if cod else 0), 2)
        keep_manual = bool(final_price_manual) or legacy_final != new_auto
        conn.execute(text(
            "UPDATE items SET purchase_price=:price, discount=:discount, rebate=:rebate, "
            "is_cod=:cod, shipping_fee=:shipping, final_price=:final, "
            "final_price_manual=:manual, purchase_date=COALESCE(purchase_date, :record_date) "
            "WHERE id=:item_id"
        ), {
            "price": price, "discount": discount, "rebate": rebate, "cod": int(cod),
            "shipping": shipping, "final": legacy_final if keep_manual else None,
            "manual": int(keep_manual), "record_date": record_date, "item_id": item_id,
        })
    conn.execute(text("DELETE FROM purchase_records WHERE record_type='purchase'"))


def _migrate_sale_records(conn) -> None:
    """售出记录并入价值记录（v1.2）：每条售出转成一条「时间 + 内容 + 价格」价值记录。

    价值取售出到手价（final_price，未手填则按旧口径计算）；内容记录渠道/账号/备注，
    便于在合并后的记录列表里看出"出闲鱼/卖出"等事件。转换后删除售出行（表保留）。
    """
    exists = conn.execute(text(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='sale_records'"
    )).scalar()
    if not exists:
        return
    rows = conn.execute(text(
        "SELECT item_id, sale_date, channel, account, deal_price, is_cod, shipping_fee, "
        "commission, refunded_to_buyer, final_price, notes, archived "
        "FROM sale_records ORDER BY item_id, sale_date, id"
    )).fetchall()
    if not rows:
        return
    from datetime import date as _date
    for item_id, sale_date, channel, account, deal_price, is_cod, shipping_fee, \
            commission, refunded_to_buyer, final_price, notes, archived in rows:
        if final_price is None:
            shipping = 0.0 if is_cod else _money(shipping_fee)
            value = round(_money(deal_price) - _money(commission) - shipping
                          - _money(refunded_to_buyer), 2)
        else:
            value = _money(final_price)
        parts = ["售出"]
        if channel:
            parts.append(f"渠道：{channel}")
        if account:
            parts.append(f"账号：{account}")
        if archived:
            parts.append("（旧子物品归档记录）")
        content = "｜".join(parts)
        if notes:
            content = f"{content}；{notes}"
        conn.execute(text(
            "INSERT INTO value_records (item_id, value_date, value, notes) "
            "VALUES (:item_id, :value_date, :value, :notes)"
        ), {
            "item_id": item_id,
            "value_date": sale_date or _date.today(),
            "value": value,
            "notes": content,
        })
    conn.execute(text("DELETE FROM sale_records"))

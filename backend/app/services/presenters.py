"""列表/详情共用的数据装配（Web API 与 MCP 共用，避免两套口径）。

这里只做"读 + 组装 dict"，不做业务校验；写路径统一在 app.services 与各 api 路由中。
"""
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Category, Image, ImageRef, Item, Location, REF_ITEM_PHOTO
from app.services import values
from app.services.images import image_url


def thumb_map(db: Session, ids: list[int]) -> dict[int, str | None]:
    """id -> 最新一张物品图片的缩略图 URL（按拍摄/添加时间倒序取首张）。"""
    if not ids:
        return {}
    rows = (
        db.query(ImageRef.ref_id, Image.thumb_name, Image.stored_name)
        .join(Image, Image.id == ImageRef.image_id)
        .filter(ImageRef.ref_type == REF_ITEM_PHOTO, ImageRef.ref_id.in_(ids))
        .order_by(func.coalesce(Image.taken_at, Image.created_at).desc())
        .all()
    )
    result: dict[int, str] = {}
    for ref_id, thumb, stored in rows:  # 已按时间倒序，首条即最新
        if ref_id not in result:
            result[ref_id] = image_url(thumb or stored)
    return result


def children_set(db: Session, ids: list[int]) -> set:
    """传入 id 中哪些有子物品。"""
    if not ids:
        return set()
    rows = db.query(Item.parent_item_id).filter(
        Item.parent_item_id.in_(ids), Item.parent_item_id.isnot(None)
    ).all()
    return {r[0] for r in rows}


def location_path_map(db: Session) -> dict[int, str]:
    """位置 id -> '家/书房/架子1' 完整路径。"""
    locs = {loc.id: loc for loc in db.query(Location).all()}

    def path_of(loc) -> str:
        parts, cur, guard = [], loc, 0
        while cur and guard < 50:
            parts.append(cur.name)
            cur = locs.get(cur.parent_id) if cur.parent_id else None
            guard += 1
        return "/".join(reversed(parts))

    return {lid: path_of(loc) for lid, loc in locs.items()}


def item_row(db: Session, item: Item, paths: dict[int, str],
             thumbs: dict, current_values: dict, cat_names: dict,
             vprices: dict | None = None, has_children: bool = False) -> dict:
    """列表行（Web 列表与 MCP 统一口径）。

    final_price = 最终价（初始价值）；current_value = 最新价值记录（无记录时=最终价）；
    value_delta = 当前价值 − 最终价（正=涨、负=跌、0=不变）。
    """
    initial = values.final_price(item)
    current = current_values.get(item.id, initial)
    return {
        "id": item.id,
        "name": item.name,
        "status": item.status,
        "item_type": item.item_type,
        "virtual_type": item.virtual_type,
        "parent_item_id": item.parent_item_id,
        "category_id": item.category_id,
        "category_name": cat_names.get(item.category_id),
        "location_id": item.location_id,
        "location_path": paths.get(item.location_id),
        "purchase_date": item.purchase_date.isoformat() if item.purchase_date else None,
        "purchase_price": item.purchase_price,
        "final_price": initial,
        "current_value": current,
        "value_delta": round(current - initial, 2),
        "virtual_price": (vprices or {}).get(item.id),
        "pricing_method": item.pricing_method,
        "use_count": item.use_count,
        "warranty_end": item.warranty_end.isoformat() if item.warranty_end else None,
        "tags": [
            {"id": t.id, "name": t.name, "color": t.color, "is_hidden": t.is_hidden}
            for t in item.tags
        ],
        "thumb_url": thumbs.get(item.id),
        "has_children": has_children,  # 由调用方批量查询传入，避免每行一次 SQL
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


def item_rows(db: Session, items: list[Item]) -> list[dict]:
    """批量装配列表行（一次查询拼齐所有关联数据）。"""
    ids = [i.id for i in items]
    paths = location_path_map(db)
    thumbs = thumb_map(db, ids)
    currents = values.current_value_map(db, items)
    vprices = values.virtual_price_map(db, ids)
    cat_names = {c.id: c.name for c in db.query(Category).all()}
    child_set = children_set(db, ids)
    return [
        item_row(db, it, paths, thumbs, currents, cat_names, vprices,
                 has_children=it.id in child_set)
        for it in items
    ]
"""物品路由：列表筛选、批量操作、聚合详情、状态变更（含主/子级联）、挂靠。"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.locations import location_path_map
from app.core.database import get_db
from app.models import (
    Category, Image, ImageRef, Item, ItemTag, Location, PurchaseRecord,
    SaleRecord, Tag, UsageRecord, ValueRecord, REF_ITEM_PHOTO,
)
from app.schemas import BatchIn, ItemIn, MoveIn, StatusIn
from app.services import cascade, values
from app.services.images import image_url

router = APIRouter(prefix="/items", tags=["items"])


def _subtree_ids(db: Session, model, root_id: int) -> list[int]:
    result, frontier = [root_id], [root_id]
    while frontier:
        rows = db.query(model.id).filter(model.parent_id.in_(frontier)).all()
        ids = [r[0] for r in rows if r[0] not in result]
        result.extend(ids)
        frontier = ids
    return result


def _thumb_map(db: Session, ids: list[int]) -> dict[int, str | None]:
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


def _sale_map(db: Session, ids: list[int]) -> dict[int, float | None]:
    if not ids:
        return {}
    rows = (
        db.query(SaleRecord)
        .filter(SaleRecord.item_id.in_(ids), SaleRecord.archived == False)  # noqa: E712
        .order_by(SaleRecord.sale_date.desc(), SaleRecord.id.desc())
        .all()
    )
    result: dict[int, float | None] = {}
    for rec in rows:
        if rec.item_id not in result:
            price = rec.final_price if rec.final_price is not None else values.sale_final_price(rec)
            result[rec.item_id] = price
    return result


def _row(db: Session, item: Item, paths: dict[int, str],
         thumbs: dict, costs: dict, sales: dict, cat_names: dict,
         vprices: dict | None = None, has_children: bool = False) -> dict:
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
        "final_cost": costs.get(item.id),
        "virtual_price": (vprices or {}).get(item.id),
        "sale_price": sales.get(item.id),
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


def _virtual_price_map(db: Session, ids: list[int]) -> dict[int, dict]:
    """包月 → 月均花费（元/月），包年 → 年均（元/年），单次 → 次均花费（元/次）。
    月/年按日历周期计算（首次充值日 → 今天的自然月/自然年数），与总成本的充值口径对应。"""
    if not ids:
        return {}
    recs = (
        db.query(PurchaseRecord)
        .filter(PurchaseRecord.item_id.in_(ids), PurchaseRecord.record_type == "recharge")
        .order_by(PurchaseRecord.record_date.asc(), PurchaseRecord.id.asc())
        .all()
    )
    agg: dict[int, dict] = {}
    for r in recs:
        a = agg.setdefault(r.item_id, {"total": 0.0, "count": 0, "first": None})
        a["total"] += r.final_price if r.final_price is not None else values.auto_final_price(r)
        a["count"] += 1
        if r.record_date and (a["first"] is None or r.record_date < a["first"]):
            a["first"] = r.record_date

    vtypes = {i.id: i.virtual_type for i in db.query(Item).filter(Item.id.in_(agg.keys())).all()} if agg else {}
    today = date.today()
    result: dict[int, dict] = {}
    for iid, a in agg.items():
        first = a["first"]
        if vtypes.get(iid) in ("monthly", "yearly") and first:
            # 经历的自然月数：同月内按 1 个月计（如 3/2 → 3/15 = 1 个月）
            months = (today.year - first.year) * 12 + (today.month - first.month) + 1
            if vtypes.get(iid) == "monthly":
                result[iid] = {"value": round(a["total"] / max(1, months), 2), "unit": "/月"}
            else:
                years = today.year - first.year + 1
                result[iid] = {"value": round(a["total"] / max(1, years), 2), "unit": "/年"}
        elif vtypes.get(iid) == "onetime":
            result[iid] = {"value": round(a["total"] / max(a["count"], 1), 2), "unit": "/次"}
    return result


def _children_set(db: Session, ids: list[int]) -> set:
    rows = db.query(Item.parent_item_id).filter(
        Item.parent_item_id.in_(ids), Item.parent_item_id.isnot(None)
    ).all()
    return {r[0] for r in rows}


def _validate_refs(db: Session, category_id, location_id):
    if category_id is not None and not db.get(Category, category_id):
        raise HTTPException(400, "分类不存在")
    if location_id is not None and not db.get(Location, location_id):
        raise HTTPException(400, "位置不存在")


def _validate_tags(db: Session, tag_ids: list[int]):
    ids = set(tag_ids or [])
    if ids and db.query(Tag.id).filter(Tag.id.in_(ids)).count() != len(ids):
        raise HTTPException(400, "存在不存在的标签")


@router.get("")
def list_items(
    db: Session = Depends(get_db),
    keyword: str | None = None,
    status: str | None = None,
    category_id: int | None = None,
    location_id: int | None = None,
    tag_id: int | None = None,
    item_type: str | None = None,
    parent: str | None = None,  # "top" 只看顶层物品
    sort: str = "updated",
    page: int = Query(1, ge=1),
    page_size: int = Query(60, ge=1, le=200),
):
    q = db.query(Item)
    if keyword:
        # autoescape 转义 %/_，避免搜索这些字符时语义错误
        q = q.filter(or_(Item.name.contains(keyword, autoescape=True),
                         Item.sn_code.contains(keyword, autoescape=True),
                         Item.notes.contains(keyword, autoescape=True)))
    if status:
        q = q.filter(Item.status == status)
    if item_type:
        q = q.filter(Item.item_type == item_type)
    if parent == "top":
        q = q.filter(Item.parent_item_id.is_(None))
    if category_id:
        q = q.filter(Item.category_id.in_(_subtree_ids(db, Category, category_id)))
    if location_id:
        q = q.filter(Item.location_id.in_(_subtree_ids(db, Location, location_id)))
    if tag_id:
        q = q.join(ItemTag, ItemTag.item_id == Item.id).filter(ItemTag.tag_id == tag_id)

    costs_all = None
    if sort == "price":
        # 按计算后的当前价值排序（与列表"价格"列展示口径一致），Python 侧排序后手动分页。
        # 家庭规模（数百条）无碍；物品上万时可改 SQL 窗口函数或物化价值列（v2 审阅 N9）
        all_items = q.order_by(Item.updated_at.desc()).all()
        costs_all = values.effective_cost_map(db, all_items)  # 展示口径统一走 values（N8）
        all_items.sort(key=lambda it: -costs_all[it.id])
        total = len(all_items)
        items = all_items[(page - 1) * page_size: page * page_size]
    else:
        order = {
            "updated": Item.updated_at.desc(),
            "name": Item.name.asc(),
            "purchase_date": Item.purchase_date.desc(),
        }.get(sort, Item.updated_at.desc())
        total = q.count()
        items = q.order_by(order).offset((page - 1) * page_size).limit(page_size).all()

    ids = [i.id for i in items]
    paths = location_path_map(db)
    thumbs = _thumb_map(db, ids)
    costs = values.cost_map(db, ids)
    sales = _sale_map(db, ids)
    vprices = _virtual_price_map(db, ids)
    cat_names = {c.id: c.name for c in db.query(Category).all()}
    child_set = _children_set(db, ids)
    rows = [
        _row(db, it, paths, thumbs, costs, sales, cat_names, vprices,
             has_children=it.id in child_set)
        for it in items
    ]
    return {"total": total, "items": rows}


@router.get("/options")
def item_options(db: Session = Depends(get_db), keyword: str | None = None, limit: int = Query(20, ge=1, le=100)):
    """选择器用的轻量搜索。"""
    q = db.query(Item)
    if keyword:
        q = q.filter(Item.name.contains(keyword, autoescape=True))
    items = q.order_by(Item.updated_at.desc()).limit(limit).all()
    thumbs = _thumb_map(db, [i.id for i in items])
    return [
        {
            "id": i.id, "name": i.name, "status": i.status, "item_type": i.item_type,
            "parent_item_id": i.parent_item_id, "thumb_url": thumbs.get(i.id),
        }
        for i in items
    ]


@router.post("")
def create_item(
    body: ItemIn,
    db: Session = Depends(get_db),
    parent_item_id: int | None = None,
):
    _validate_refs(db, body.category_id, body.location_id)
    _validate_tags(db, body.tag_ids)
    data = body.model_dump(exclude={"tag_ids"})
    item = Item(**data)
    if body.item_type == "virtual" and body.virtual_type is None:
        item.virtual_type = "permanent"
    db.add(item)
    db.flush()
    for tid in set(body.tag_ids):
        db.add(ItemTag(item_id=item.id, tag_id=tid))
    if parent_item_id is not None:
        try:
            cascade.move_under(db, item, parent_item_id)
        except ValueError as e:
            raise HTTPException(400, str(e))
    db.commit()
    return {"id": item.id}


@router.get("/{item_id}")
def get_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    paths = location_path_map(db)
    thumbs = _thumb_map(db, [item.id])
    costs = values.cost_map(db, [item.id])
    sales = _sale_map(db, [item.id])
    vprices = _virtual_price_map(db, [item.id])
    cat_names = {c.id: c.name for c in db.query(Category).all()}
    has_children = item.id in _children_set(db, [item.id])
    return _row(db, item, paths, thumbs, costs, sales, cat_names, vprices,
                has_children=has_children)


@router.get("/{item_id}/full")
def get_item_full(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")

    paths = location_path_map(db)
    cat = db.get(Category, item.category_id) if item.category_id else None

    # 图片按用途分组（按拍摄时间优先倒序，与图库排序一致）
    refs = (
        db.query(ImageRef, Image)
        .join(Image, Image.id == ImageRef.image_id)
        .filter(ImageRef.ref_type.in_(["item_photo", "item_proof", "item_invoice"]),
                ImageRef.ref_id == item.id)
        .order_by(func.coalesce(Image.taken_at, Image.created_at).desc())
        .all()
    )
    images = {"photos": [], "proofs": [], "invoices": []}
    for ref, img in refs:
        bucket = {"item_photo": "photos", "item_proof": "proofs", "item_invoice": "invoices"}[ref.ref_type]
        images[bucket].append({
            "ref_id": ref.id, "image_id": img.id, "url": image_url(img.stored_name),
            "thumb_url": image_url(img.thumb_name or img.stored_name),
            "original_name": img.original_name, "size": img.size,
            "width": img.width, "height": img.height,
            "taken_at": img.taken_at.isoformat() if img.taken_at else None,
            "created_at": img.created_at.isoformat() if img.created_at else None,
        })

    purchases = []
    for r in db.query(PurchaseRecord).filter(PurchaseRecord.item_id == item.id)\
            .order_by(PurchaseRecord.record_date.desc(), PurchaseRecord.id.desc()).all():
        purchases.append({
            "id": r.id, "record_type": r.record_type, "title": r.title,
            "record_date": r.record_date.isoformat() if r.record_date else None,
            "platform": r.platform, "account": r.account,
            "price": r.price, "discount": r.discount, "rebate": r.rebate,
            "ecards_used": r.ecards_used, "is_cod": r.is_cod, "shipping_fee": r.shipping_fee,
            "final_price": r.final_price if r.final_price is not None else values.auto_final_price(r),
            "final_price_manual": r.final_price_manual, "notes": r.notes,
        })

    sales = []
    for r in db.query(SaleRecord).filter(SaleRecord.item_id == item.id)\
            .order_by(SaleRecord.sale_date.desc(), SaleRecord.id.desc()).all():
        sales.append({
            "id": r.id, "sale_date": r.sale_date.isoformat() if r.sale_date else None,
            "channel": r.channel, "account": r.account, "buyer_info": r.buyer_info,
            "deal_price": r.deal_price, "is_cod": r.is_cod, "shipping_fee": r.shipping_fee,
            "commission": r.commission, "refunded_to_buyer": r.refunded_to_buyer,
            "has_dispute": r.has_dispute,
            "final_price": r.final_price if r.final_price is not None else values.sale_final_price(r),
            "final_price_manual": r.final_price_manual,
            "notes": r.notes, "archived": r.archived,
        })

    usages = []
    for r in db.query(UsageRecord).filter(UsageRecord.item_id == item.id)\
            .order_by(UsageRecord.display_date.desc(), UsageRecord.id.desc()).all():
        usages.append({
            "id": r.id, "record_date": r.record_date.isoformat(),
            "display_date": r.display_date.isoformat(), "action": r.action,
            "from_status": r.from_status, "to_status": r.to_status,
            "count_delta": r.count_delta, "notes": r.notes,
        })

    valuations = []
    for r in db.query(ValueRecord).filter(ValueRecord.item_id == item.id)\
            .order_by(ValueRecord.value_date.desc(), ValueRecord.id.desc()).all():
        valuations.append({
            "id": r.id, "value_date": r.value_date.isoformat(),
            "value": r.value, "notes": r.notes,
        })

    child_rows = db.query(Item).filter(Item.parent_item_id == item.id)\
        .order_by(Item.id).all()
    cthumbs = _thumb_map(db, [c.id for c in child_rows])
    children = [
        {"id": c.id, "name": c.name, "status": c.status, "item_type": c.item_type,
         "thumb_url": cthumbs.get(c.id), "sold_via_parent_id": c.sold_via_parent_id}
        for c in child_rows
    ]

    parent = None
    if item.parent_item_id:
        p = db.get(Item, item.parent_item_id)
        if p:
            parent = {"id": p.id, "name": p.name, "status": p.status}
    sold_via = None
    if item.sold_via_parent_id:
        p = db.get(Item, item.sold_via_parent_id)
        if p:
            sold_via = {"id": p.id, "name": p.name}

    return {
        "item": {
            "id": item.id, "name": item.name, "item_type": item.item_type,
            "virtual_type": item.virtual_type, "status": item.status,
            "parent_item_id": item.parent_item_id,
            "category_id": item.category_id,
            "category_name": cat.name if cat else None,
            "location_id": item.location_id,
            "location_path": paths.get(item.location_id),
            "purchase_date": item.purchase_date.isoformat() if item.purchase_date else None,
            "purchase_price": item.purchase_price,
            "pricing_method": item.pricing_method,
            "warranty_end": item.warranty_end.isoformat() if item.warranty_end else None,
            "sn_code": item.sn_code, "notes": item.notes,
            "use_count": item.use_count,
            "auto_renew": item.auto_renew, "renew_cycle": item.renew_cycle,
            "renew_start_date": item.renew_start_date.isoformat() if item.renew_start_date else None,
            "total_cost": item.total_cost,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None,
        },
        "category": {"id": cat.id, "name": cat.name, "icon": cat.icon} if cat else None,
        "tags": [{"id": t.id, "name": t.name, "color": t.color, "is_hidden": t.is_hidden}
                 for t in item.tags],
        "images": images,
        "purchases": purchases,
        "sales": sales,
        "usages": usages,
        "valuations": valuations,
        "children": children,
        "parent": parent,
        "sold_via_parent": sold_via,
        "value": values.compute_value(item, db),
    }


@router.put("/{item_id}")
def update_item(item_id: int, body: ItemIn, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    _validate_refs(db, body.category_id, body.location_id)
    _validate_tags(db, body.tag_ids)
    for k, v in body.model_dump(exclude={"tag_ids"}).items():
        setattr(item, k, v)
    if body.item_type == "virtual" and body.virtual_type is None:
        item.virtual_type = "permanent"
    db.query(ItemTag).filter(ItemTag.item_id == item.id).delete()
    for tid in set(body.tag_ids):
        db.add(ItemTag(item_id=item.id, tag_id=tid))
    db.commit()
    return {"ok": True}


@router.delete("/{item_id}")
def delete_item(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    n = cascade.delete_subtree(db, item)
    db.commit()
    return {"ok": True, "deleted": n}


@router.post("/{item_id}/status")
def change_status(item_id: int, body: StatusIn, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    if item.parent_item_id:
        p = db.get(Item, item.parent_item_id)
        if p and p.status == "sold" and body.status != "sold":
            raise HTTPException(400, f"主物品「{p.name}」已售出，子物品状态请随主物品管理")
    cascade.change_status(db, item, body.status, body.display_date, body.notes)
    db.commit()
    return {"ok": True, "status": item.status}


@router.post("/{item_id}/move")
def move_item(item_id: int, body: MoveIn, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    try:
        cascade.move_under(db, item, body.parent_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return {"ok": True}


@router.post("/batch")
def batch_operate(body: BatchIn, db: Session = Depends(get_db)):
    ids = list(dict.fromkeys(body.ids))
    if not ids:
        raise HTTPException(400, "未选择物品")
    count = 0
    if body.action == "status":
        if body.status not in ["in_use", "idle", "lent", "disabled", "sold", "fault", "scrapped"]:
            raise HTTPException(400, "状态不合法")
        for iid in ids:
            item = db.get(Item, iid)
            if item:
                cascade.change_status(db, item, body.status)
                count += 1
    elif body.action in ("tag", "untag"):
        _validate_tags(db, body.tag_ids)
        for iid in ids:
            for tid in set(body.tag_ids):
                exists = db.query(ItemTag).filter_by(item_id=iid, tag_id=tid).first()
                if body.action == "tag" and not exists:
                    db.add(ItemTag(item_id=iid, tag_id=tid))
                    count += 1
                elif body.action == "untag" and exists:
                    db.delete(exists)
                    count += 1
    elif body.action == "category":
        if not db.get(Category, body.category_id):
            raise HTTPException(400, "分类不存在")
        count = db.query(Item).filter(Item.id.in_(ids)).update(
            {"category_id": body.category_id}, synchronize_session=False)
    elif body.action == "location":
        if body.location_id is not None and not db.get(Location, body.location_id):
            raise HTTPException(400, "位置不存在")
        count = db.query(Item).filter(Item.id.in_(ids)).update(
            {"location_id": body.location_id}, synchronize_session=False)
    elif body.action == "delete":
        # 先记录要删的子树，父子同选时跳过已删节点（避免重复计数/重复删除）
        deleted: set[int] = set()
        for iid in ids:
            if iid in deleted:
                continue
            item = db.get(Item, iid)
            if item:
                subtree = cascade.subtree_ids(db, item.id)
                deleted.update(subtree)
                cascade.delete_subtree(db, item)
                count += len(subtree)
    db.commit()
    return {"ok": True, "count": count}


@router.get("/{item_id}/value")
def item_value(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    return values.compute_value(item, db)

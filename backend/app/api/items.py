"""物品路由：列表筛选、批量操作、聚合详情、状态变更（含主/子级联）、挂靠。"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    Category, Image, ImageRef, Item, ItemTag, Location, RechargeRecord, Tag,
    UsageRecord, ValueRecord, USER_SETTABLE_STATUSES,
)
from app.schemas import BatchIn, ItemIn, MoveIn, StatusIn
from app.services import cascade, values
from app.services.images import image_url
from app.services.presenters import (
    children_set, item_row, item_rows, location_path_map, thumb_map,
)

router = APIRouter(prefix="/items", tags=["items"])


def _subtree_ids(db: Session, model, root_id: int) -> list[int]:
    result, frontier = [root_id], [root_id]
    while frontier:
        rows = db.query(model.id).filter(model.parent_id.in_(frontier)).all()
        ids = [r[0] for r in rows if r[0] not in result]
        result.extend(ids)
        frontier = ids
    return result


def _validate_refs(db: Session, category_id, location_id):
    if category_id is not None and not db.get(Category, category_id):
        raise HTTPException(400, "分类不存在")
    if location_id is not None and not db.get(Location, location_id):
        raise HTTPException(400, "位置不存在")


def _validate_tags(db: Session, tag_ids: list[int]):
    ids = set(tag_ids or [])
    if ids and db.query(Tag.id).filter(Tag.id.in_(ids)).count() != len(ids):
        raise HTTPException(400, "存在不存在的标签")


def _ensure_status_editable(item: Item):
    """子物品状态由主物品决定，不允许用户单独修改。"""
    if cascade.status_locked(item):
        raise HTTPException(
            400, "该物品是子物品，状态随主物品管理，不可单独修改；如需修改请先解除挂靠")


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

    if sort == "price":
        # 按当前价值排序（与列表"价值"列展示口径一致），Python 侧排序后手动分页。
        # 家庭规模（数百条）无碍；物品上万时可改 SQL 窗口函数或物化价值列（v2 审阅 N9）
        all_items = q.order_by(Item.updated_at.desc()).all()
        current_values = values.current_value_map(db, all_items)
        all_items.sort(key=lambda it: -current_values[it.id])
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

    rows = item_rows(db, items)
    return {"total": total, "items": rows}


@router.get("/options")
def item_options(db: Session = Depends(get_db), keyword: str | None = None, limit: int = Query(20, ge=1, le=100)):
    """选择器用的轻量搜索。"""
    q = db.query(Item)
    if keyword:
        q = q.filter(Item.name.contains(keyword, autoescape=True))
    items = q.order_by(Item.updated_at.desc()).limit(limit).all()
    thumbs = thumb_map(db, [i.id for i in items])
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
    data["status"] = "idle"  # 新建物品一律为闲置状态（挂靠时由 cascade 改为子物品）
    manual = data.get("final_price") is not None
    data["final_price_manual"] = manual
    if not manual:
        data["final_price"] = None  # 留空 = 按价格−优惠−返利+运费自动计算（不落库，随时重算）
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
    thumbs = thumb_map(db, [item.id])
    currents = values.current_value_map(db, [item])
    vprices = values.virtual_price_map(db, [item.id])
    cat_names = {c.id: c.name for c in db.query(Category).all()}
    has_children = item.id in children_set(db, [item.id])
    return item_row(db, item, paths, thumbs, currents, cat_names, vprices,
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

    recharges = []
    for r in db.query(RechargeRecord).filter(RechargeRecord.item_id == item.id)\
            .order_by(RechargeRecord.record_date.desc(), RechargeRecord.id.desc()).all():
        recharges.append({
            "id": r.id, "title": r.title,
            "record_date": r.record_date.isoformat() if r.record_date else None,
            "platform": r.platform, "account": r.account,
            "price": r.price,
            "final_price": r.final_price if r.final_price is not None else r.price,
            "final_price_manual": r.final_price_manual, "notes": r.notes,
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
            "value": r.value, "content": r.notes,
        })

    child_rows = db.query(Item).filter(Item.parent_item_id == item.id)\
        .order_by(Item.id).all()
    cthumbs = thumb_map(db, [c.id for c in child_rows])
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
            "discount": item.discount, "rebate": item.rebate,
            "is_cod": item.is_cod, "shipping_fee": item.shipping_fee,
            "final_price": values.final_price(item),
            "final_price_manual": item.final_price_manual,
            "pricing_method": item.pricing_method,
            "warranty_end": item.warranty_end.isoformat() if item.warranty_end else None,
            "model": item.model,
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
        "recharges": recharges,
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
    if "tag_ids" in body.model_fields_set:
        _validate_tags(db, body.tag_ids)
    # exclude_unset：前端只提交编辑页出现的字段，未提交的（如使用次数、总成本）不能被默认值覆盖
    data = body.model_dump(exclude={"tag_ids"}, exclude_unset=True)
    manual = data.get("final_price") is not None
    if "final_price" in data:
        data["final_price_manual"] = manual
        if not manual:
            data["final_price"] = None  # 留空 = 自动计算
    for k, v in data.items():
        setattr(item, k, v)
    if body.item_type == "virtual" and item.virtual_type is None:
        item.virtual_type = "permanent"
    if "tag_ids" in body.model_fields_set:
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
    _ensure_status_editable(item)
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
    skipped = 0
    if body.action == "status":
        if body.status not in USER_SETTABLE_STATUSES:
            raise HTTPException(400, "状态不合法")
        for iid in ids:
            item = db.get(Item, iid)
            if item:
                if cascade.status_locked(item):
                    skipped += 1  # 子物品状态由主物品决定，跳过
                    continue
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
    return {"ok": True, "count": count, "skipped": skipped}


@router.get("/{item_id}/value")
def item_value(item_id: int, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(404, "物品不存在")
    return values.compute_value(item, db)

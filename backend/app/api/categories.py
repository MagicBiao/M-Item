from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Category, Image, ImageRef, Item, REF_CATEGORY_ICON
from app.schemas import CategoryIn
from app.services.images import image_url

router = APIRouter(prefix="/categories", tags=["categories"])


def _sync_icon_ref(db: Session, cat: Category):
    db.query(ImageRef).filter(
        ImageRef.ref_type == REF_CATEGORY_ICON, ImageRef.ref_id == cat.id
    ).delete()
    if cat.icon_image_id:
        db.add(ImageRef(image_id=cat.icon_image_id, ref_type=REF_CATEGORY_ICON, ref_id=cat.id))


def _would_cycle(db: Session, cat_id: int, new_parent: int | None) -> bool:
    seen, cur = set(), new_parent
    while cur is not None and cur not in seen:
        if cur == cat_id:
            return True
        seen.add(cur)  # 防止数据已存在环时死循环
        parent = db.get(Category, cur)
        cur = parent.parent_id if parent else None
    return False


@router.get("/tree")
def category_tree(db: Session = Depends(get_db)):
    cats = db.query(Category).order_by(Category.sort_order, Category.id).all()
    counts: dict[int, int] = {}
    for cid, in db.query(Item.category_id).filter(Item.category_id.isnot(None)).all():
        counts[cid] = counts.get(cid, 0) + 1

    icon_map: dict[int, int] = {
        r.ref_id: r.image_id
        for r in db.query(ImageRef).filter(ImageRef.ref_type == REF_CATEGORY_ICON).all()
    }
    url_map: dict[int, str | None] = {}
    if icon_map:
        for img in db.query(Image).filter(Image.id.in_(set(icon_map.values()))).all():
            url_map[img.id] = image_url(img.stored_name)

    by_parent: dict[int | None, list[dict]] = {}
    for c in cats:
        icon_img_id = icon_map.get(c.id)
        by_parent.setdefault(c.parent_id, []).append({
            "id": c.id, "name": c.name, "parent_id": c.parent_id,
            "icon": c.icon, "icon_image_id": c.icon_image_id,
            "icon_image_url": url_map.get(icon_img_id) if icon_img_id else None,
            "sort_order": c.sort_order, "item_count": counts.get(c.id, 0),
            "children": [],
        })

    def fill(pid: int | None) -> list[dict]:
        for node in by_parent.get(pid, []):
            node["children"] = fill(node["id"])
        return by_parent.get(pid, [])

    return fill(None)


def _validate_icon_image(db: Session, icon_image_id):
    if icon_image_id is not None and not db.get(Image, icon_image_id):
        raise HTTPException(400, "图标图片不存在")


@router.post("")
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    if body.parent_id is not None and not db.get(Category, body.parent_id):
        raise HTTPException(400, "父分类不存在")
    _validate_icon_image(db, body.icon_image_id)
    cat = Category(**body.model_dump())
    db.add(cat)
    db.flush()
    _sync_icon_ref(db, cat)
    db.commit()
    return {"id": cat.id}


@router.put("/{cat_id}")
def update_category(cat_id: int, body: CategoryIn, db: Session = Depends(get_db)):
    cat = db.get(Category, cat_id)
    if not cat:
        raise HTTPException(404, "分类不存在")
    if body.parent_id == cat_id or (body.parent_id and _would_cycle(db, cat_id, body.parent_id)):
        raise HTTPException(400, "不能把分类挂到自己和自己的子分类下")
    if body.parent_id is not None and not db.get(Category, body.parent_id):
        raise HTTPException(400, "父分类不存在")
    _validate_icon_image(db, body.icon_image_id)
    for k, v in body.model_dump().items():
        setattr(cat, k, v)
    _sync_icon_ref(db, cat)
    db.commit()
    return {"ok": True}


@router.delete("/{cat_id}")
def delete_category(cat_id: int, db: Session = Depends(get_db)):
    cat = db.get(Category, cat_id)
    if not cat:
        raise HTTPException(404, "分类不存在")
    if db.query(Category).filter(Category.parent_id == cat_id).count():
        raise HTTPException(400, "请先删除或移走子分类")
    if db.query(Item).filter(Item.category_id == cat_id).count():
        raise HTTPException(400, "该分类下仍有物品，请先移动物品")
    db.query(ImageRef).filter(
        ImageRef.ref_type == REF_CATEGORY_ICON, ImageRef.ref_id == cat_id
    ).delete()
    db.delete(cat)
    db.commit()
    return {"ok": True}

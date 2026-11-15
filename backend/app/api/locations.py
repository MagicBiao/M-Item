from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Image, ImageRef, Item, Location, REF_LOCATION_IMAGE
from app.services.images import image_url

router = APIRouter(prefix="/locations", tags=["locations"])


class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)  # v2 审阅 N11：与分类一致的非空/长度校验
    parent_id: int | None = None
    code: str | None = None   # 不填则按层级自动生成，如 2-2-1
    image_id: int | None = None
    sort_order: int = 0


def _sync_image_ref(db: Session, loc: Location):
    db.query(ImageRef).filter(
        ImageRef.ref_type == REF_LOCATION_IMAGE, ImageRef.ref_id == loc.id
    ).delete()
    if loc.image_id:
        db.add(ImageRef(image_id=loc.image_id, ref_type=REF_LOCATION_IMAGE, ref_id=loc.id))


def _auto_code(db: Session, parent_id: int | None) -> str:
    if parent_id is None:
        base = str(db.query(Location).filter(Location.parent_id.is_(None)).count() + 1)
    else:
        parent = db.get(Location, parent_id)
        siblings = db.query(Location).filter(Location.parent_id == parent_id).count() + 1
        base = f"{parent.code or parent.id}-{siblings}"
    # 防止编号冲突（中间删过导致占用）
    code, i = base, 2
    while db.query(Location).filter(Location.code == code).count():
        code = f"{base}({i})"
        i += 1
    return code


def _would_cycle(db: Session, loc_id: int, new_parent: int | None) -> bool:
    seen, cur = set(), new_parent
    while cur is not None and cur not in seen:
        if cur == loc_id:
            return True
        seen.add(cur)
        p = db.get(Location, cur)
        cur = p.parent_id if p else None
    return False


@router.get("/tree")
def location_tree(db: Session = Depends(get_db)):
    locs = db.query(Location).order_by(Location.sort_order, Location.id).all()
    counts: dict[int, int] = {}
    for lid, in db.query(Item.location_id).filter(Item.location_id.isnot(None)).all():
        counts[lid] = counts.get(lid, 0) + 1
    img_ids = {l.image_id for l in locs if l.image_id}
    url_map = {}
    if img_ids:
        for img in db.query(Image).filter(Image.id.in_(img_ids)).all():
            url_map[img.id] = image_url(img.stored_name)

    by_parent: dict[int | None, list[dict]] = {}
    for l in locs:
        by_parent.setdefault(l.parent_id, []).append({
            "id": l.id, "name": l.name, "parent_id": l.parent_id,
            "code": l.code, "image_id": l.image_id,
            "image_url": url_map.get(l.image_id) if l.image_id else None,
            "sort_order": l.sort_order, "item_count": counts.get(l.id, 0),
            "children": [],
        })

    def fill(pid):
        for node in by_parent.get(pid, []):
            node["children"] = fill(node["id"])
        return by_parent.get(pid, [])

    return fill(None)


def location_path_map(db: Session) -> dict[int, str]:
    """id -> '家/书房/架子1' 完整路径。"""
    locs = {l.id: l for l in db.query(Location).all()}

    def path_of(loc) -> str:
        parts, cur, guard = [], loc, 0
        while cur and guard < 50:
            parts.append(cur.name)
            cur = locs.get(cur.parent_id) if cur.parent_id else None
            guard += 1
        return "/".join(reversed(parts))

    return {lid: path_of(l) for lid, l in locs.items()}


@router.post("")
def create_location(body: LocationIn, db: Session = Depends(get_db)):
    if body.parent_id is not None and not db.get(Location, body.parent_id):
        raise HTTPException(400, "父位置不存在")
    if body.image_id is not None and not db.get(Image, body.image_id):
        raise HTTPException(400, "位置图片不存在")
    loc = Location(
        name=body.name, parent_id=body.parent_id, sort_order=body.sort_order,
        code=body.code or _auto_code(db, body.parent_id), image_id=body.image_id,
    )
    if body.code and db.query(Location).filter(Location.code == body.code).count():
        raise HTTPException(400, f"编号 {body.code} 已被使用")
    db.add(loc)
    db.flush()
    _sync_image_ref(db, loc)
    db.commit()
    return {"id": loc.id, "code": loc.code}


@router.put("/{loc_id}")
def update_location(loc_id: int, body: LocationIn, db: Session = Depends(get_db)):
    loc = db.get(Location, loc_id)
    if not loc:
        raise HTTPException(404, "位置不存在")
    if body.parent_id == loc_id or (body.parent_id and _would_cycle(db, loc_id, body.parent_id)):
        raise HTTPException(400, "不能把位置挂到自己或自己的子位置下")
    if body.parent_id is not None and not db.get(Location, body.parent_id):
        raise HTTPException(400, "父位置不存在")
    if body.image_id is not None and not db.get(Image, body.image_id):
        raise HTTPException(400, "位置图片不存在")
    if body.code and body.code != loc.code:
        dup = db.query(Location).filter(Location.code == body.code, Location.id != loc_id).count()
        if dup:
            raise HTTPException(400, f"编号 {body.code} 已被使用")
    reparented = body.parent_id != loc.parent_id
    loc.name = body.name
    loc.parent_id = body.parent_id
    loc.sort_order = body.sort_order
    if body.code:  # 显式填写优先
        loc.code = body.code
    elif reparented:
        # 换父级且未显式填写编号时自动重算（如 1-2-1 移到别的根下，避免编号与层级脱节）
        loc.code = _auto_code(db, body.parent_id)
    loc.image_id = body.image_id
    _sync_image_ref(db, loc)
    db.commit()
    return {"ok": True}


@router.delete("/{loc_id}")
def delete_location(loc_id: int, db: Session = Depends(get_db)):
    loc = db.get(Location, loc_id)
    if not loc:
        raise HTTPException(404, "位置不存在")
    if db.query(Location).filter(Location.parent_id == loc_id).count():
        raise HTTPException(400, "请先删除或移走子位置")
    if db.query(Item).filter(Item.location_id == loc_id).count():
        raise HTTPException(400, "该位置下仍有物品，请先移动物品")
    db.query(ImageRef).filter(
        ImageRef.ref_type == REF_LOCATION_IMAGE, ImageRef.ref_id == loc_id
    ).delete()
    db.delete(loc)
    db.commit()
    return {"ok": True}

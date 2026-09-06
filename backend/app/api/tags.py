from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import ItemTag, Tag
from app.schemas import TagIn

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("")
def list_tags(db: Session = Depends(get_db)):
    tags = db.query(Tag).order_by(Tag.is_hidden, Tag.name).all()
    counts: dict[int, int] = {}
    for tid, in db.query(ItemTag.tag_id).all():
        counts[tid] = counts.get(tid, 0) + 1
    return [
        {
            "id": t.id, "name": t.name, "is_hidden": t.is_hidden,
            "color": t.color, "usage_count": counts.get(t.id, 0),
        }
        for t in tags
    ]


@router.post("")
def create_tag(body: TagIn, db: Session = Depends(get_db)):
    if db.query(Tag).filter(Tag.name == body.name).count():
        raise HTTPException(400, "同名标签已存在")
    tag = Tag(**body.model_dump())
    db.add(tag)
    db.commit()
    return {"id": tag.id}


@router.put("/{tag_id}")
def update_tag(tag_id: int, body: TagIn, db: Session = Depends(get_db)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(404, "标签不存在")
    dup = db.query(Tag).filter(Tag.name == body.name, Tag.id != tag_id).count()
    if dup:
        raise HTTPException(400, "同名标签已存在")
    for k, v in body.model_dump().items():
        setattr(tag, k, v)
    db.commit()
    return {"ok": True}


@router.delete("/{tag_id}")
def delete_tag(tag_id: int, db: Session = Depends(get_db)):
    tag = db.get(Tag, tag_id)
    if not tag:
        raise HTTPException(404, "标签不存在")
    db.query(ItemTag).filter(ItemTag.tag_id == tag_id).delete()
    db.delete(tag)
    db.commit()
    return {"ok": True}

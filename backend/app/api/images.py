"""图床：上传、列表（含引用信息）、孤儿检测与清理。"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Category, Image, ImageRef, Item, Location
from app.schemas import RefIn
from app.services.images import (
    delete_image_files, discard_written_files, find_orphans, image_url, save_upload,
)

router = APIRouter(prefix="/images", tags=["images"])

logger = logging.getLogger("mitem.images")

MAX_UPLOAD_SIZE = 20 * 1024 * 1024  # 单文件 20MB 上限，防止超大文件耗尽内存

REF_LABELS = {
    "item_photo": "物品图片", "item_proof": "购买凭证", "item_invoice": "发票文件",
    "category_icon": "分类图标", "location_image": "位置图片",
}


def _ref_target_name(db: Session, ref: ImageRef) -> str | None:
    try:
        if ref.ref_type.startswith("item_"):
            obj = db.get(Item, ref.ref_id)
        elif ref.ref_type == "category_icon":
            obj = db.get(Category, ref.ref_id)
        elif ref.ref_type == "location_image":
            obj = db.get(Location, ref.ref_id)
        else:
            obj = None
        return getattr(obj, "name", None)
    except Exception:
        return None


def _image_out(db: Session, img: Image, with_refs: bool = True) -> dict:
    out = {
        "id": img.id, "url": image_url(img.stored_name),
        "thumb_url": image_url(img.thumb_name or img.stored_name),
        "original_name": img.original_name, "mime": img.mime, "ext": img.ext,
        "size": img.size, "width": img.width, "height": img.height,
        "taken_at": img.taken_at.isoformat() if img.taken_at else None,
        "created_at": img.created_at.isoformat() if img.created_at else None,
        "is_system": img.is_system,
        "is_doc": img.ext not in (".webp", ".jpg", ".jpeg", ".png", ".gif", ".bmp"),
    }
    if with_refs:
        refs = []
        for r in db.query(ImageRef).filter(ImageRef.image_id == img.id).all():
            name = _ref_target_name(db, r)
            refs.append({
                "ref_type": r.ref_type,
                "label": REF_LABELS.get(r.ref_type, r.ref_type),
                "target_name": name,
                "nav": {"item_photo": "/items/{id}", "item_proof": "/items/{id}",
                        "item_invoice": "/items/{id}"}.get(r.ref_type, "") .format(id=r.ref_id)
                        if r.ref_type.startswith("item_") else "",
                "target_id": r.ref_id,
            })
        out["refs"] = refs
    return out


@router.post("/upload")
def upload_images(
    files: list[UploadFile] = File(...),
    mode: str = Query("normal", pattern="^(normal|icon)$"),
    system: bool = Query(False, description="标记为系统图片（不可删除、不参与孤儿清理）"),
    db: Session = Depends(get_db),
):
    written: list[str] = []  # 本次请求写入的文件，失败时统一清理（DB 回滚不留孤儿）
    out = []
    try:
        for f in files:
            data = f.file.read(MAX_UPLOAD_SIZE + 1)
            if len(data) > MAX_UPLOAD_SIZE:
                raise ValueError(f"文件 {f.filename} 超过 20MB 大小限制")
            img = save_upload(db, f.filename, data, mode=mode, written=written)
            if system and not img.is_system:
                img.is_system = True
            out.append(_image_out(db, img, with_refs=False))
    except ValueError as e:
        db.rollback()
        discard_written_files(written)
        logger.warning("上传失败已回滚并清理 %s 个文件：%s", len(written), e)
        raise HTTPException(400, str(e))
    except Exception:
        db.rollback()
        discard_written_files(written)
        logger.exception("上传处理异常，已回滚并清理 %s 个文件", len(written))
        raise HTTPException(400, "文件处理失败")
    db.commit()
    return out


@router.get("")
def list_images(
    db: Session = Depends(get_db),
    sort: str = Query("taken", pattern="^(taken|added)$"),
    filter: str = Query("all", pattern="^(all|orphan|used)$"),
    page: int = 1,
    page_size: int = 60,
):
    q = db.query(Image)
    if filter == "orphan":
        orphans = find_orphans(db)
        q = q.filter(Image.id.in_([i.id for i in orphans] or [0]))
    elif filter == "used":
        used = {r.image_id for r in db.query(ImageRef.image_id).all()}
        q = q.filter(Image.id.in_(used or [0]))

    if sort == "taken":
        # 默认拍摄日期，没有拍摄日期的按添加日期
        q = q.order_by(func.coalesce(Image.taken_at, Image.created_at).desc())
    else:
        q = q.order_by(Image.created_at.desc())

    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return {"total": total, "images": [_image_out(db, i) for i in rows]}


@router.get("/stats")
def image_stats(db: Session = Depends(get_db)):
    total_size = db.query(Image.size).all()
    orphans = find_orphans(db)
    return {
        "count": len(total_size),
        "total_size": sum(s for s, in total_size),
        "orphan_count": len(orphans),
        "orphan_size": sum(i.size for i in orphans),
    }


@router.get("/orphans")
def orphan_list(db: Session = Depends(get_db)):
    return [_image_out(db, i) for i in find_orphans(db)]


class CleanupIn(BaseModel):
    image_ids: Optional[list[int]] = None  # 不传=清理全部孤儿（系统图片始终跳过）


class SystemFlagIn(BaseModel):
    is_system: bool


@router.post("/{image_id}/system")
def set_system_flag(image_id: int, body: SystemFlagIn, db: Session = Depends(get_db)):
    img = db.get(Image, image_id)
    if not img:
        raise HTTPException(404, "图片不存在")
    img.is_system = body.is_system
    db.commit()
    return {"ok": True}


@router.post("/cleanup")
def cleanup(payload: CleanupIn, db: Session = Depends(get_db)):
    if payload.image_ids is None:
        targets = find_orphans(db)  # 已排除系统图片
    else:
        targets = []
        for i in payload.image_ids:
            img = db.get(Image, i)
            if img and not img.is_system and not db.query(ImageRef).filter(
                    ImageRef.image_id == i).first():
                targets.append(img)
    count = 0
    for img in targets:
        delete_image_files(db, img)
        count += 1
    db.commit()
    return {"ok": True, "deleted": count}


@router.delete("/{image_id}")
def delete_image(image_id: int, db: Session = Depends(get_db)):
    img = db.get(Image, image_id)
    if not img:
        raise HTTPException(404, "图片不存在")
    if img.is_system:
        raise HTTPException(400, "系统图片不可删除，请先取消系统标记")
    # 仍被引用时禁止删除：否则会留下悬空引用/外键报错（分类图标、位置图片是外键列）
    if db.query(ImageRef).filter(ImageRef.image_id == image_id).count():
        raise HTTPException(400, "图片仍被使用，请先移除引用")
    if db.query(Category).filter(Category.icon_image_id == image_id).count() or \
            db.query(Location).filter(Location.image_id == image_id).count():
        raise HTTPException(400, "图片仍是分类图标/位置图片，请先解除引用")
    delete_image_files(db, img)
    db.commit()
    return {"ok": True}


# ---- 引用管理：把上传好的图片挂到实体上 ----

def _ref_target_exists(db: Session, ref_type: str, ref_id: int) -> bool:
    if ref_type.startswith("item_"):
        return db.get(Item, ref_id) is not None
    if ref_type == "category_icon":
        return db.get(Category, ref_id) is not None
    if ref_type == "location_image":
        return db.get(Location, ref_id) is not None
    return False


@router.post("/refs")
def create_ref(body: RefIn, db: Session = Depends(get_db)):
    img = db.get(Image, body.image_id)
    if not img:
        raise HTTPException(404, "图片不存在")
    if not _ref_target_exists(db, body.ref_type, body.ref_id):
        raise HTTPException(400, "引用目标不存在")
    exists = db.query(ImageRef).filter_by(
        image_id=body.image_id, ref_type=body.ref_type, ref_id=body.ref_id).first()
    if exists:
        return {"id": exists.id}
    ref = ImageRef(image_id=body.image_id, ref_type=body.ref_type, ref_id=body.ref_id)
    db.add(ref)
    db.commit()
    return {"id": ref.id}


@router.delete("/refs/{ref_id}")
def delete_ref(ref_id: int, db: Session = Depends(get_db)):
    ref = db.get(ImageRef, ref_id)
    if not ref:
        raise HTTPException(404, "引用不存在")
    db.delete(ref)
    db.commit()
    return {"ok": True}

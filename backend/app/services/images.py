"""图片管线：上传 -> EXIF 拍摄时间提取 -> 压缩/统一格式 -> 缩略图 -> 入库。

- 普通图片：最长边缩至 max_edge（默认1920），转 WebP quality（默认82）
- 图标模式（mode=icon）：方形居中裁切 256px WebP，统一清晰度和大小
- PDF 等文件：原样存储（发票凭证），不生成缩略图
- sha256 去重：完全相同的文件复用已有记录
"""
import hashlib
import io
import uuid
from datetime import datetime
from pathlib import Path

from PIL import Image as PILImage, ImageOps
from sqlalchemy.orm import Session

from app.core.config import FILES_DIR
from app.models import Image

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
DOC_EXTS = {".pdf"}
ICON_EDGE = 256
# 解压炸弹防护：单图最多 5000 万像素（约 8K×6K），超过直接拒绝，避免 20MB 压缩图撑爆内存
MAX_PIXELS = 50_000_000


def image_url(stored_name: str | None) -> str | None:
    return f"/files/{stored_name}" if stored_name else None


def get_image_params(db: Session) -> dict:
    from app.services.settings import get_setting
    cfg = get_setting(db, "image")
    return {
        "max_edge": int(cfg.get("max_edge", 1920)),
        "quality": int(cfg.get("quality", 82)),
        "thumb_edge": int(cfg.get("thumb_edge", 480)),
    }


def _exif_taken_at(img: PILImage.Image) -> datetime | None:
    try:
        exif = img.getexif()
        raw = exif.get_ifd(0x8769).get(36867) or exif.get(306)
        if raw:
            return datetime.strptime(str(raw)[:19], "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    return None


def _save_processed(img: PILImage.Image, path: Path, quality: int) -> tuple[int, int]:
    if img.mode in ("P", "LA"):
        img = img.convert("RGBA")
    elif img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    img.save(path, "WEBP", quality=quality, method=6)
    return img.width, img.height


def _resize_max(img: PILImage.Image, max_edge: int) -> PILImage.Image:
    longest = max(img.width, img.height)
    if longest > max_edge:
        ratio = max_edge / longest
        img = img.resize((max(1, round(img.width * ratio)), max(1, round(img.height * ratio))), PILImage.LANCZOS)
    return img


def _find_duplicated(db: Session, sha: str, ext: str, mode: str) -> "Image | None":
    """同 sha256 去重时校验产出形态一致（普通图带缩略图、图标 256 方图、文档按扩展名），
    避免同一文件先以普通图上传、再以图标上传时拿到未裁切的普通图。"""
    q = db.query(Image).filter(Image.sha256 == sha)
    if ext in DOC_EXTS:
        return q.filter(Image.ext == ext).first()
    if mode == "icon":
        return q.filter(
            Image.ext == ".webp", Image.thumb_name.is_(None),
            Image.width == ICON_EDGE, Image.height == ICON_EDGE,
        ).first()
    return q.filter(Image.ext == ".webp", Image.thumb_name.isnot(None)).first()


def save_upload(db: Session, filename: str, data: bytes, mode: str = "normal",
                written: list[str] | None = None) -> Image:
    """处理并入库。written 传入列表时，登记本次写入的相对路径（请求失败时统一清理）。"""
    ext = Path(filename or "").suffix.lower() or ".bin"
    sha = hashlib.sha256(data).hexdigest()
    existing = _find_duplicated(db, sha, ext, mode)
    if existing:
        return existing

    now = datetime.now()
    rel_dir = f"images/{now:%Y/%m}"
    out_dir = FILES_DIR / rel_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    uid = uuid.uuid4().hex

    if ext in DOC_EXTS:
        stored = f"{rel_dir}/{uid}{ext}"
        (FILES_DIR / stored).write_bytes(data)
        if written is not None:
            written.append(stored)
        img_row = Image(
            stored_name=stored, original_name=filename or stored, mime="application/pdf",
            ext=ext, size=len(data), sha256=sha,
        )
        db.add(img_row)
        db.flush()
        return img_row

    if ext not in IMAGE_EXTS:
        raise ValueError(f"不支持的文件类型: {ext}")

    try:
        src = PILImage.open(io.BytesIO(data))
    except PILImage.DecompressionBombError:
        raise ValueError("图片像素过大（超过安全上限），请压缩后再上传")
    if src.width * src.height > MAX_PIXELS:
        raise ValueError(
            f"图片像素过大（{src.width}×{src.height}），单图上限 5000 万像素")
    taken_at = _exif_taken_at(src)
    src = ImageOps.exif_transpose(src)
    params = get_image_params(db)

    if mode == "icon":
        side = min(src.width, src.height)
        left, top = (src.width - side) // 2, (src.height - side) // 2
        img = src.crop((left, top, left + side, top + side)).resize((ICON_EDGE, ICON_EDGE), PILImage.LANCZOS)
    else:
        img = _resize_max(src, params["max_edge"])

    stored = f"{rel_dir}/{uid}.webp"
    w, h = _save_processed(img, FILES_DIR / stored, params["quality"])
    if written is not None:
        written.append(stored)

    thumb_name = None
    if mode != "icon":
        thumb = _resize_max(img, params["thumb_edge"])
        thumb_name = f"{rel_dir}/{uid}_t.webp"
        _save_processed(thumb, FILES_DIR / thumb_name, 75)
        if written is not None:
            written.append(thumb_name)

    img_row = Image(
        stored_name=stored, thumb_name=thumb_name, original_name=filename or stored,
        mime="image/webp", ext=".webp", size=(FILES_DIR / stored).stat().st_size,
        width=w, height=h, taken_at=taken_at, sha256=sha,
    )
    db.add(img_row)
    db.flush()
    return img_row


def discard_written_files(rel_paths: list[str]) -> None:
    """请求失败时删除本次已写入的文件（DB 已回滚，防止留下图库永远找不到的孤儿文件）。"""
    for rel in rel_paths:
        try:
            (FILES_DIR / rel).unlink(missing_ok=True)
        except OSError:
            pass


def delete_image_files(db: Session, image: Image) -> None:
    from app.models import ImageRef
    db.query(ImageRef).filter(ImageRef.image_id == image.id).delete()
    for rel in (image.stored_name, image.thumb_name):
        if rel:
            p = FILES_DIR / rel
            if p.exists():
                p.unlink()
    db.delete(image)


def find_orphans(db: Session, include_system: bool = False) -> list[Image]:
    """无任何引用的图片。系统图片不视为孤儿（即使未被引用也受保护）。"""
    from app.models import ImageRef
    ref_ids = {r.image_id for r in db.query(ImageRef.image_id).all()}
    return [i for i in db.query(Image).all()
            if i.id not in ref_ids and (include_system or not i.is_system)]

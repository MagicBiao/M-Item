"""设置：外观/图像参数/密码保护/数据库备份下载与恢复。"""
import datetime
import os

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import DB_PATH, VERSION
from app.core.database import get_db, reset_engine
from app.core.security import hash_password, verify_password
from app.models import Base, Image
from app.schemas import PasswordIn, SettingsIn
from app.services.settings import ensure_auth_secret, get_setting, put_setting

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def read_settings(db: Session = Depends(get_db)):
    cfg = get_setting(db, "auth")
    return {
        "image": get_setting(db, "image"),
        "appearance": get_setting(db, "appearance"),
        "dashboard": get_setting(db, "dashboard"),
        "auth": {"enabled": bool(cfg.get("enabled")), "has_password": bool(cfg.get("password_hash"))},
        "version": VERSION,
    }


@router.put("")
def write_settings(body: SettingsIn, db: Session = Depends(get_db)):
    if body.image is not None:
        put_setting(db, "image", body.image)
    if body.appearance is not None:
        put_setting(db, "appearance", body.appearance)
    if body.dashboard is not None:
        put_setting(db, "dashboard", body.dashboard)
    db.commit()
    return {"ok": True}


@router.post("/password")
def set_password(body: PasswordIn, db: Session = Depends(get_db)):
    cfg = get_setting(db, "auth")
    if cfg.get("password_hash") and not verify_password(body.old_password or "", cfg["password_hash"]):
        raise HTTPException(400, "旧密码不正确")
    put_setting(db, "auth", {"password_hash": hash_password(body.new_password),
                             "token_secret": ensure_auth_secret(db)})
    db.commit()
    return {"ok": True}


class AuthToggle(BaseModel):
    enabled: bool


@router.post("/auth")
def toggle_auth(body: AuthToggle, db: Session = Depends(get_db)):
    cfg = get_setting(db, "auth")
    if body.enabled and not cfg.get("password_hash"):
        raise HTTPException(400, "请先设置密码再开启密码保护")
    put_setting(db, "auth", {"enabled": body.enabled})
    db.commit()
    return {"ok": True}


@router.get("/backup")
def download_backup(db: Session = Depends(get_db)):
    get_setting(db, "auth")  # 触发一次连接，确保库文件存在
    filename = f"mitem-backup-{datetime.date.today():%Y%m%d}.db"
    return FileResponse(DB_PATH, filename=filename, media_type="application/octet-stream")


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """用上传的备份文件覆盖当前数据库。校验通过后释放连接、换文件、重建引擎。"""
    data = await file.read()
    if not data.startswith(b"SQLite format 3\x00"):
        raise HTTPException(400, "不是有效的 SQLite 数据库文件")

    tmp = DB_PATH.with_suffix(".restore.tmp")
    tmp.write_bytes(data)
    check = create_engine(f"sqlite:///{tmp.as_posix()}")
    try:
        with check.connect() as conn:
            conn.execute(text("PRAGMA integrity_check"))
            found = conn.execute(text(
                "SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN ('items', 'settings')"
            )).scalar()
            if not found:
                raise HTTPException(400, "备份文件缺少 M-Item 数据表，请确认文件来源")
    except HTTPException:
        check.dispose()
        tmp.unlink(missing_ok=True)
        raise
    except Exception:
        check.dispose()
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, "备份文件损坏，无法读取")
    check.dispose()

    db.close()          # 释放当前会话连接
    reset_engine()      # 释放引擎文件锁
    os.replace(tmp, DB_PATH)
    from app.core.database import engine as new_engine  # reset 后的新引擎
    Base.metadata.create_all(bind=new_engine)
    return {"ok": True}


@router.get("/storage")
def storage_stats(db: Session = Depends(get_db)):
    sizes = db.query(Image.size).all()
    return {
        "db_size": DB_PATH.stat().st_size if DB_PATH.exists() else 0,
        "image_count": len(sizes),
        "image_size": sum(s for s, in sizes),
    }

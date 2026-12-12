"""设置：外观/图像参数/密码保护/数据库备份下载与恢复。"""
import datetime
import logging
import os
import shutil
import sqlite3
import threading
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.core.config import DATA_DIR, DB_PATH, VERSION
from app.core.database import get_db, reset_engine
from app.core.migrations import run_migrations
from app.core.security import hash_password, verify_password
from app.models import Base, Image
from app.schemas import McpToggleIn, PasswordIn, SettingsIn
from app.services.settings import (
    ensure_mcp_token, get_setting, put_setting, rotate_auth_secret, rotate_mcp_token,
)

router = APIRouter(prefix="/settings", tags=["settings"])

logger = logging.getLogger("mitem.settings")

_restore_lock = threading.Lock()  # 恢复全流程互斥（v2 审阅 N2）

# 恢复前自动快照保留份数（误恢复的"后悔药"）
PRERESTORE_KEEP = 5


def _snapshot_db(target: Path) -> None:
    """用 sqlite backup API 生成一致性快照（备份下载与恢复前备份共用）。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(DB_PATH)
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def _snapshot_backup_dir() -> Path:
    return DATA_DIR / "backups"


def _prune_pre_restore_backups() -> None:
    """只保留最近 PRERESTORE_KEEP 份恢复前快照。"""
    backups = sorted(_snapshot_backup_dir().glob("pre-restore-*.db"))
    for old in backups[:-PRERESTORE_KEEP]:
        try:
            old.unlink(missing_ok=True)
        except OSError:
            pass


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
    # 无条件轮换 token_secret：所有已签发 token 立即失效（防泄露场景下旧 token 继续有效）
    put_setting(db, "auth", {"password_hash": hash_password(body.new_password),
                             "token_secret": rotate_auth_secret(db)})
    db.commit()
    logger.info("密码已修改，token_secret 已轮换（所有旧 token 失效）")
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
    logger.info("密码保护已%s", "开启" if body.enabled else "关闭")
    return {"ok": True}


@router.get("/backup")
def download_backup(db: Session = Depends(get_db)):
    """先备份出一致性快照（sqlite backup API）再下载，避免流式传输期间有写入导致备份不一致。
    临时名加 uuid 后缀：并发下载互不覆盖（v2 审阅 N3）。"""
    get_setting(db, "auth")  # 触发一次连接，确保库文件存在
    tmp = DB_PATH.with_name(f"backup-{uuid4().hex}.tmp")
    _snapshot_db(tmp)
    filename = f"mitem-backup-{datetime.date.today():%Y%m%d}.db"
    # 下载完成后删除临时快照
    return FileResponse(tmp, filename=filename, media_type="application/octet-stream",
                        background=BackgroundTask(tmp.unlink, True))


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """用上传的备份文件覆盖当前数据库。

    全流程（写临时文件 → 三重校验 → 当前库自动快照 → 换文件 → 补迁移）都在
    _restore_lock 内串行执行；并发恢复直接 429（v2 审阅 N2）。"""
    if _restore_lock.locked():
        raise HTTPException(429, "正在恢复数据库，请稍后再试")
    # 分块读取并即时限流：超过上限立刻中断，避免把超大文件整个读进内存
    max_size = 500 * 1024 * 1024
    chunks: list[bytes] = []
    size = 0
    while True:
        chunk = await file.read(4 * 1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > max_size:
            raise HTTPException(400, "备份文件过大（超过 500MB），请确认文件来源")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data.startswith(b"SQLite format 3\x00"):
        raise HTTPException(400, "不是有效的 SQLite 数据库文件")

    with _restore_lock:
        tmp = DB_PATH.with_name(f"restore-{uuid4().hex}.tmp")
        tmp.write_bytes(data)
        check = create_engine(f"sqlite:///{tmp.as_posix()}")
        try:
            with check.connect() as conn:
                # integrity_check 结果必须实际读取判断（损坏的库返回非 ok）
                integrity = conn.execute(text("PRAGMA integrity_check")).scalar()
                if integrity != "ok":
                    raise HTTPException(400, f"备份文件完整性校验未通过（{integrity}），无法恢复")
                # 必需表必须全部存在
                found = conn.execute(text(
                    "SELECT count(*) FROM sqlite_master WHERE type='table' AND name IN ('items', 'settings')"
                )).scalar()
                if found != 2:
                    raise HTTPException(400, "备份文件缺少 M-Item 数据表，请确认文件来源")
                # items 关键列必须存在（防止恢复成不兼容/非本应用的库）
                item_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(items)"))}
                required = {"id", "name", "status", "item_type"}
                missing = required - item_cols
                if missing:
                    raise HTTPException(
                        400, f"备份文件 items 表缺少关键字段 {sorted(missing)}，版本不兼容")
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
        # 恢复前把当前库快照留档，误恢复可用它回滚（保留最近 5 份）
        pre = _snapshot_backup_dir() / f"pre-restore-{datetime.datetime.now():%Y%m%d-%H%M%S}.db"
        _snapshot_db(pre)
        _prune_pre_restore_backups()
        logger.info("恢复前已快照当前数据库 -> %s", pre.name)

        os.replace(tmp, DB_PATH)
        try:
            from app.core.database import engine as new_engine  # reset 后的新引擎
            Base.metadata.create_all(bind=new_engine)  # 补建新版本才有的表
            run_migrations(new_engine)                 # 补旧表缺列与数据迁移（与启动同一路径）
        except Exception:
            # 换库后补迁移失败：用恢复前快照回滚，避免服务停在半损坏状态
            logger.exception("恢复后补迁移失败，回滚到恢复前数据库")
            try:
                shutil.copy2(pre, DB_PATH)
            finally:
                reset_engine()
            raise HTTPException(500, "恢复失败（补迁移出错），已回滚到恢复前数据")
    logger.info("数据库恢复完成（来源：上传备份）")
    return {"ok": True}


@router.get("/storage")
def storage_stats(db: Session = Depends(get_db)):
    sizes = db.query(Image.size).all()
    return {
        "db_size": DB_PATH.stat().st_size if DB_PATH.exists() else 0,
        "image_count": len(sizes),
        "image_size": sum(s for s, in sizes),
    }


# ---- MCP（AI 接入）----
# 令牌用于 AI 客户端连接 /mcp：长期有效，独立于 Web 登录态，可在设置页重置。

@router.get("/mcp")
def read_mcp(db: Session = Depends(get_db)):
    cfg = get_setting(db, "mcp")
    token = ensure_mcp_token(db)  # 首次访问时自动生成
    db.commit()
    logger.info("读取 MCP 配置（enabled=%s）", bool(cfg.get("enabled", True)))
    return {"enabled": bool(cfg.get("enabled", True)), "token": token}


@router.put("/mcp")
def write_mcp(body: McpToggleIn, db: Session = Depends(get_db)):
    put_setting(db, "mcp", {"enabled": body.enabled})
    db.commit()
    logger.info("MCP 服务已%s", "开启" if body.enabled else "关闭")
    return {"ok": True, "enabled": body.enabled}


@router.post("/mcp/rotate")
def rotate_mcp(db: Session = Depends(get_db)):
    token = rotate_mcp_token(db)
    db.commit()
    logger.info("MCP 令牌已重置（旧令牌立即失效）")
    return {"ok": True, "token": token}

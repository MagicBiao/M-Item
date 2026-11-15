from threading import Lock
import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import make_token, verify_password
from app.schemas import LoginIn
from app.services.settings import ensure_auth_secret, get_setting

router = APIRouter(prefix="/auth", tags=["auth"])

logger = logging.getLogger("mitem.auth")

# 登录失败限速：连续失败达到阈值后锁定一段时间（内存计数，单用户场景足够）。
# 取舍（v2 审阅 N7）：计数为全局而非按 IP——攻击者故意失败 5 次可把主人锁在门外
# 120 秒；家庭单用户场景下"防在线穷举"收益大于该 DoS 风险，故不按 IP 区分。
FAIL_LIMIT = 5
LOCK_SECONDS = 120
_fail_lock = Lock()
_fail_count = 0
_lock_until = 0.0


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    return {"enabled": bool(get_setting(db, "auth").get("enabled"))}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    global _fail_count, _lock_until
    cfg = get_setting(db, "auth")
    if not cfg.get("enabled"):
        return {"token": None}  # 未启用密码保护，前端直接放行

    with _fail_lock:
        now = time.time()
        if now < _lock_until:
            wait = int(_lock_until - now) + 1
            logger.warning("登录被限速拒绝（锁定剩余 %s 秒）", wait)
            raise HTTPException(429, f"失败次数过多，请 {wait} 秒后再试")

    if not verify_password(body.password, cfg.get("password_hash")):
        with _fail_lock:
            _fail_count += 1
            logger.warning("登录失败（第 %s 次连续失败）", _fail_count)
            if _fail_count >= FAIL_LIMIT:
                _lock_until = time.time() + LOCK_SECONDS
                _fail_count = 0
                logger.warning("连续失败达 %s 次，锁定登录 %s 秒", FAIL_LIMIT, LOCK_SECONDS)
        raise HTTPException(status_code=401, detail="密码错误")

    with _fail_lock:
        _fail_count = 0
        _lock_until = 0.0
    secret = ensure_auth_secret(db)
    db.commit()
    logger.info("登录成功")
    return {"token": make_token(secret)}

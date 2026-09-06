from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import make_token, verify_password
from app.schemas import LoginIn
from app.services.settings import ensure_auth_secret, get_setting

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    return {"enabled": bool(get_setting(db, "auth").get("enabled"))}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    cfg = get_setting(db, "auth")
    if not cfg.get("enabled"):
        return {"token": None}  # 未启用密码保护，前端直接放行
    if not verify_password(body.password, cfg.get("password_hash")):
        raise HTTPException(status_code=401, detail="密码错误")
    secret = ensure_auth_secret(db)
    db.commit()
    return {"token": make_token(secret)}

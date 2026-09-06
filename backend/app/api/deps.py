from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import check_token
from app.services.settings import get_setting


def verify_auth(request: Request, db: Session = Depends(get_db)) -> None:
    """可选密码保护：设置中开启后，除 /api/auth/* 外全部需要 Bearer token。"""
    cfg = get_setting(db, "auth")
    if not cfg.get("enabled"):
        return
    header = request.headers.get("Authorization", "")
    token = header[7:] if header.startswith("Bearer ") else None
    if not check_token(cfg.get("token_secret"), token):
        raise HTTPException(status_code=401, detail="未登录或登录已过期")

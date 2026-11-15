from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import check_token
from app.services.settings import get_setting


def check_request_auth(request: Request, db: Session,
                       query_token: str | None = None) -> None:
    """统一校验逻辑。普通函数，直接调用（如 /files 路由）；
    不要作为路由依赖使用——带 query_token 参数会让所有端点的 OpenAPI 都多出 token 查询参数。"""
    cfg = get_setting(db, "auth")
    if not cfg.get("enabled"):
        return
    header = request.headers.get("Authorization", "")
    token = header[7:] if header.startswith("Bearer ") else None
    token = token or query_token
    if not check_token(cfg.get("token_secret"), token):
        raise HTTPException(status_code=401, detail="未登录或登录已过期")


def verify_auth(request: Request, db: Session = Depends(get_db)) -> None:
    """API 路由依赖：开启密码保护后全部需要 Bearer token。
    仅接受请求头，不声明查询参数（v2 审阅 N4）。"""
    check_request_auth(request, db)

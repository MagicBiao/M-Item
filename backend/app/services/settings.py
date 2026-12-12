"""设置存取：settings 表，值为 JSON。"""
import json
import secrets

from sqlalchemy.orm import Session

from app.models import Setting

DEFAULTS: dict[str, dict] = {
    "image": {"max_edge": 1920, "quality": 82, "thumb_edge": 480},
    "appearance": {"theme_color": "#4F6EF2", "dark": False},
    "auth": {"enabled": False, "password_hash": None, "token_secret": None},
    "dashboard": {"card_order": []},  # 空 = 使用默认顺序
    # MCP（AI 接入）：enabled=是否开放服务，token=长期访问令牌（Bearer）
    "mcp": {"enabled": True, "token": None},
}


def get_setting(db: Session, key: str) -> dict:
    row = db.get(Setting, key)
    data = json.loads(row.value) if row and row.value else {}
    return {**DEFAULTS.get(key, {}), **data}


def put_setting(db: Session, key: str, patch: dict) -> dict:
    merged = {**get_setting(db, key), **patch}
    row = db.get(Setting, key)
    if not row:
        row = Setting(key=key, value="{}")
        db.add(row)
    row.value = json.dumps(merged, ensure_ascii=False)
    db.flush()
    return merged


def ensure_auth_secret(db: Session) -> str:
    cfg = get_setting(db, "auth")
    if not cfg.get("token_secret"):
        cfg = put_setting(db, "auth", {"token_secret": secrets.token_hex(32)})
    return cfg["token_secret"]


def rotate_auth_secret(db: Session) -> str:
    """无条件轮换 token_secret：修改密码时调用，使全部已签发 token 立即失效。"""
    cfg = put_setting(db, "auth", {"token_secret": secrets.token_hex(32)})
    return cfg["token_secret"]


# ---- MCP（AI 接入）令牌 ----

def ensure_mcp_token(db: Session) -> str:
    """MCP 长期令牌：首次使用时自动生成，之后保持不变（除非手动重置）。"""
    cfg = get_setting(db, "mcp")
    if not cfg.get("token"):
        cfg = put_setting(db, "mcp", {"token": secrets.token_urlsafe(32)})
    return cfg["token"]


def rotate_mcp_token(db: Session) -> str:
    """重置 MCP 令牌：旧令牌立即失效，需在 AI 客户端更新配置。"""
    cfg = put_setting(db, "mcp", {"token": secrets.token_urlsafe(32)})
    return cfg["token"]

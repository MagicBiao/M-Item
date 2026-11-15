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

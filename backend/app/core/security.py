"""简单认证：可选密码保护 + HMAC 签名 token（单用户家庭自用场景）。"""
import hashlib
import hmac
import secrets
import time

TOKEN_TTL = 30 * 86400  # 30 天


def hash_password(password: str) -> str:
    salt = secrets.token_hex(8)
    digest = hashlib.sha256(f"{salt}:{password}".encode()).hexdigest()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    calc = hashlib.sha256(f"{salt}:{password}".encode()).hexdigest()
    return hmac.compare_digest(calc, digest)


def make_token(secret: str) -> str:
    exp = int(time.time()) + TOKEN_TTL
    sig = hmac.new(secret.encode(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def check_token(secret: str | None, token: str | None) -> bool:
    if not secret or not token or "." not in token:
        return False
    exp_str, sig = token.split(".", 1)
    if not exp_str.isdigit():
        return False
    expect = hmac.new(secret.encode(), exp_str.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expect, sig):
        return False
    return int(exp_str) > time.time()

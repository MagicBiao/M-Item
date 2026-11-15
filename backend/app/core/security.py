"""简单认证：可选密码保护 + HMAC 签名 token（单用户家庭自用场景）。

密码哈希使用 PBKDF2-HMAC-SHA256（标准库实现，60 万轮迭代），
旧版单轮加盐 SHA-256 哈希仍可校验（用户下次修改密码时自动迁移到新格式）。
"""
import hashlib
import hmac
import secrets
import time

TOKEN_TTL = 30 * 86400  # 30 天
PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2$"):
        # 新格式：pbkdf2$<iterations>$<salt>$<digest>
        try:
            _, iters, salt, digest = stored.split("$", 3)
            calc = hashlib.pbkdf2_hmac(
                "sha256", password.encode(), salt.encode(), int(iters)
            ).hex()
            return hmac.compare_digest(calc, digest)
        except Exception:
            return False
    # 旧格式（v1.0）：salt$sha256(salt:password)，兼容旧库校验
    if "$" not in stored:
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

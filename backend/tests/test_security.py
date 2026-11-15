"""security.py 密码哈希与 token 测试（含旧格式兼容）。"""
import time

from app.core import security


def test_hash_password_pbkdf2_format():
    h = security.hash_password("secret123")
    assert h.startswith("pbkdf2$600000$")
    assert security.verify_password("secret123", h)
    assert not security.verify_password("wrong", h)
    # 同一密码两次哈希盐不同
    assert h != security.hash_password("secret123")


def test_verify_legacy_sha256_hash():
    """v1.0 旧库的单轮加盐 SHA-256 哈希仍可校验（登录不受升级影响）。"""
    import hashlib
    import secrets
    salt = secrets.token_hex(8)
    legacy = f"{salt}${hashlib.sha256(f'{salt}:oldpass'.encode()).hexdigest()}"
    assert security.verify_password("oldpass", legacy)
    assert not security.verify_password("newpass", legacy)


def test_verify_invalid_stored():
    assert not security.verify_password("x", None)
    assert not security.verify_password("x", "")
    assert not security.verify_password("x", "garbage")
    assert not security.verify_password("x", "pbkdf2$bad$format")


def test_token_roundtrip():
    secret = "a" * 64
    token = security.make_token(secret)
    assert security.check_token(secret, token)
    assert not security.check_token("b" * 64, token)  # secret 不同
    assert not security.check_token(secret, "badtoken")
    assert not security.check_token(None, token)


def test_token_expiry():
    secret = "a" * 64
    expired = f"{int(time.time()) - 10}.{security.hmac.new(secret.encode(), str(int(time.time()) - 10).encode(), security.hashlib.sha256).hexdigest()}"
    assert not security.check_token(secret, expired)

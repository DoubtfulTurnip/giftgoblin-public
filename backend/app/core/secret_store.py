import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken

_PREFIX = "enc:v1:"


def _fernet() -> Fernet:
    key = os.environ.get("SECRET_KEY", "")
    if not key:
        from app.core.config import settings

        key = settings.SECRET_KEY
    digest = hashlib.sha256(f"giftgoblin-settings:{key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(value: str) -> str:
    return _PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt_secret(stored: str | None) -> str | None:
    if not stored:
        return None
    if not stored.startswith(_PREFIX):
        return stored
    try:
        return _fernet().decrypt(stored[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        return None

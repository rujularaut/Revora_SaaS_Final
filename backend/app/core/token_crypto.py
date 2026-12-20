"""Encryption at rest for third-party tokens (Fernet: AES-128-CBC + HMAC-SHA256)."""
from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import settings


class TokenDecryptionError(Exception):
    """The stored value cannot be read with the configured key(s)."""


def _fernet() -> MultiFernet:
    # The first key encrypts; the others can still decrypt, which allows rotation.
    keys = [k.strip() for k in (settings.GOOGLE_TOKEN_ENCRYPTION_KEY or "").split(",") if k.strip()]
    if not keys:
        raise TokenDecryptionError("GOOGLE_TOKEN_ENCRYPTION_KEY is not configured")
    return MultiFernet([Fernet(k) for k in keys])


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise TokenDecryptionError("Stored token cannot be decrypted") from None

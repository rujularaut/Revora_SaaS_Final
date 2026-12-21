"""Encryption at rest for third-party tokens (Fernet: AES-128-CBC + HMAC-SHA256).

GOOGLE_TOKEN_ENCRYPTION_KEY holds one or more keys. The first encrypts; all can decrypt. Every
stored value names the key that it needs:

    v1:<key id>:<Fernet token>

The id is a fingerprint of the key, so nobody has to number keys, and a wrong number cannot
make tokens unreadable. Values from before (a bare Fernet token) can still be read.
How to change the key: see app/rotate_google_key.py.
"""
import hashlib
from typing import Dict

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

VERSION = "v1"


class TokenDecryptionError(Exception):
    """The stored value cannot be read with the configured key(s)."""


def key_id(key: str) -> str:
    """Reveals nothing about the key, which has 256 random bits."""
    return hashlib.sha256(b"tickreply-key-id:" + key.encode()).hexdigest()[:12]


def _keys() -> Dict[str, Fernet]:
    """By id, the encrypting key first."""
    keys = [k.strip() for k in (settings.GOOGLE_TOKEN_ENCRYPTION_KEY or "").split(",") if k.strip()]
    if not keys:
        raise TokenDecryptionError("GOOGLE_TOKEN_ENCRYPTION_KEY is not configured")
    return {key_id(k): Fernet(k) for k in keys}


def current_key_id() -> str:
    return next(iter(_keys()))


def encrypt(value: str) -> str:
    name, fernet = next(iter(_keys().items()))
    return f"{VERSION}:{name}:{fernet.encrypt(value.encode()).decode()}"


def decrypt(value: str) -> str:
    keys = _keys()
    candidates = list(keys.values())
    token = value
    if value.startswith(f"{VERSION}:"):
        _, name, token = (value.split(":", 2) + [""])[:3]
        if name not in keys:
            raise TokenDecryptionError("The key of this stored token is not configured")
        candidates = [keys[name]]
    for fernet in candidates:
        try:
            return fernet.decrypt(token.encode()).decode()
        except InvalidToken:
            continue
    raise TokenDecryptionError("Stored token cannot be decrypted") from None


def uses_current_key(value: str) -> bool:
    return value.startswith(f"{VERSION}:{current_key_id()}:")

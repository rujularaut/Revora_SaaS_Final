"""Twilio webhook request validation.

Twilio signs each webhook request with the account auth token:

    signature = base64(hmac_sha1(auth_token, full_url + sorted_param_concatenation))

The auth token is read from settings and is never logged, echoed or returned. Only the
result of the comparison is exposed.
"""
import base64
import hashlib
import hmac
from typing import Dict, Optional

from app.core.config import settings


def compute_twilio_signature(url: str, params: Dict[str, str], auth_token: str) -> str:
    """Build the X-Twilio-Signature value Twilio would send for this request."""
    payload = url
    for key in sorted(params):
        payload += key + (params[key] or "")
    digest = hmac.new(auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("utf-8")


def is_valid_twilio_signature(
    url: str,
    params: Dict[str, str],
    signature: Optional[str],
    auth_token: Optional[str],
) -> bool:
    """Constant-time comparison of a received signature against the expected one."""
    if not signature or not auth_token:
        return False
    try:
        expected = compute_twilio_signature(url, params, auth_token)
    except Exception:
        # Never log the token or the signature; a failure here is simply "not valid".
        return False
    # As bytes: comparing text raises an error if the received header is not ASCII.
    return hmac.compare_digest(expected.encode(), signature.encode("utf-8", "replace"))


def should_validate_signature() -> bool:
    """Always, except when disabled for local webhook testing. Startup already refuses that
    setting on a server; checked again here."""
    return bool(settings.TWILIO_WEBHOOK_VALIDATE) or not settings.is_local


def get_validation_token() -> str:
    """Auth token used for signature checks. Callers must never log the result."""
    return (settings.TWILIO_AUTH_TOKEN or "").strip()
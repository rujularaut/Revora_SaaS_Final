"""TEMPORARY: local signup without a WhatsApp code, for testing Google OAuth.

Everything belonging to this is found by searching for "dev_otp_bypass", "DEV_OTP_BYPASS",
"dev-signup", "UserSignupBase", "create_account" and "skipPhoneVerification".
"""
import ipaddress
import logging

from fastapi import HTTPException, Request

from app.core.config import settings

logger = logging.getLogger(__name__)

#: Present when a proxy or tunnel (ngrok, for example) relayed the request. Such a request
#: can arrive from 127.0.0.1 although the person is somewhere else.
FORWARDING_HEADERS = ("forwarded", "via", "x-forwarded-for", "x-forwarded-host", "x-real-ip")


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (getattr(address, "ipv4_mapped", None) or address).is_loopback


def is_local_request(request: Request) -> bool:
    """Both ends are this machine and nothing relayed the request."""
    return (
        request.client is not None
        and _is_loopback(request.client.host)
        and _is_loopback(request.url.hostname or "")
        and not any(header in request.headers for header in FORWARDING_HEADERS)
    )


def require_dev_otp_bypass(request: Request) -> None:
    """Behave as if the endpoint did not exist unless every condition holds."""
    # Startup already refuses the flag outside development; checked again on each request.
    if not (settings.DEV_OTP_BYPASS and settings.is_explicit_development and is_local_request(request)):
        raise HTTPException(status_code=404, detail="Not Found")
    logger.warning("DEV_OTP_BYPASS: signup without phone verification.")

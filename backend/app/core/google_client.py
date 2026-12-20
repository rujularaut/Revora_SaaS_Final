"""HTTP calls to Google OAuth and the Google Business Profile APIs.

Stateless: knows nothing about the database. Failures become GoogleError with a message
that is safe to show to the user. Tokens, codes and response bodies are never logged,
and secrets are only sent in request bodies or headers, never in URLs.
"""
import base64
import hashlib
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx
from jose import JWTError, jwt

from app.core.config import settings

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
ACCOUNTS_URL = "https://mybusinessaccountmanagement.googleapis.com/v1/accounts"
LOCATIONS_URL = "https://mybusinessbusinessinformation.googleapis.com/v1/{account}/locations"

BUSINESS_SCOPE = "https://www.googleapis.com/auth/business.manage"
SCOPES = ["openid", "email", BUSINESS_SCOPE]

ACCOUNT_NAME = re.compile(r"^accounts/\d{1,30}$")
LOCATION_NAME = re.compile(r"^locations/\d{1,30}$")

MAX_PAGES = 20


class GoogleError(Exception):
    """A Google operation failed. `detail` is safe for API responses."""

    def __init__(self, code: str, detail: str, status_code: int = 502):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.status_code = status_code


class InvalidGrant(Exception):
    """Google no longer accepts the authorization code or refresh token."""


class Unauthorized(Exception):
    """Google rejected the access token."""


def build_client() -> httpx.AsyncClient:
    """Create the HTTP client (replaced in tests)."""
    return httpx.AsyncClient(timeout=15.0)


def redirect_uri() -> str:
    return (settings.GOOGLE_REDIRECT_URI or "").strip() or settings.FRONTEND_URL.rstrip("/") + "/"


def missing_configuration() -> List[str]:
    names = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_TOKEN_ENCRYPTION_KEY")
    return [n for n in names if not (getattr(settings, n) or "").strip()]


def require_configuration() -> None:
    missing = missing_configuration()
    if missing:
        logger.error("Google integration is not configured: missing %s", ", ".join(missing))
        raise GoogleError(
            "GOOGLE_NOT_CONFIGURED", "Google connection is not available yet. Please contact support.", 503
        )


def authorization_url(state: str, code_verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest()).rstrip(b"=")
    return f"{AUTH_URL}?" + urlencode({
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
        # offline + consent: Google only reliably returns a refresh token this way.
        "access_type": "offline",
        "prompt": "consent select_account",
    })


def _json(response: httpx.Response) -> Dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


async def _send(method: str, url: str, **kwargs: Any) -> httpx.Response:
    try:
        async with build_client() as client:
            return await client.request(method, url, **kwargs)
    except httpx.HTTPError as err:
        logger.warning("Google request failed: %s", type(err).__name__)
        raise GoogleError("GOOGLE_UNAVAILABLE", "Google could not be reached. Please try again.") from None


async def _token_request(form: Dict[str, str]) -> Dict[str, Any]:
    response = await _send("POST", TOKEN_URL, data={
        **form,
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
    })
    body = _json(response)
    if response.status_code == 200 and body.get("access_token"):
        return body

    error = str(body.get("error") or "unknown")
    if error == "invalid_grant":
        raise InvalidGrant()
    logger.error("Google token endpoint failed (HTTP %s, %s)", response.status_code, error[:50])
    if error in ("invalid_client", "unauthorized_client", "redirect_uri_mismatch"):
        # Our configuration is wrong; the user's grant may be perfectly fine.
        raise GoogleError(
            "GOOGLE_NOT_CONFIGURED", "Google connection is misconfigured. Please contact support.", 503
        )
    raise GoogleError("GOOGLE_UNAVAILABLE", "Google could not complete the request. Please try again.")


async def exchange_code(code: str, code_verifier: str) -> Dict[str, Any]:
    return await _token_request({
        "grant_type": "authorization_code",
        "code": code,
        "code_verifier": code_verifier,
        "redirect_uri": redirect_uri(),
    })


async def refresh_access_token(refresh_token: str) -> Dict[str, Any]:
    return await _token_request({"grant_type": "refresh_token", "refresh_token": refresh_token})


async def revoke(token: str) -> bool:
    """Revoke the whole grant. True if it is certainly no longer valid."""
    try:
        response = await _send("POST", REVOKE_URL, data={"token": token})
    except GoogleError:
        return False
    return response.status_code == 200 or _json(response).get("error") == "invalid_token"


def identity_from(token_response: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """Return (subject, email). The ID token came straight from Google over TLS, so its
    signature needs no check (OpenID Connect Core 3.1.3.7), but audience and issuer do."""
    try:
        claims = jwt.get_unverified_claims(str(token_response.get("id_token") or ""))
    except JWTError:
        claims = {}
    if (
        claims.get("aud") != settings.GOOGLE_CLIENT_ID.strip()
        or claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com")
        or not claims.get("sub")
    ):
        raise GoogleError("GOOGLE_UNAVAILABLE", "Google returned an unexpected response. Please try again.")
    return str(claims["sub"]), claims.get("email")


def _raise_api_error(response: httpx.Response) -> None:
    if response.status_code == 401:
        raise Unauthorized()

    error = _json(response).get("error")
    error = error if isinstance(error, dict) else {}
    details = [d for d in error.get("details") or [] if isinstance(d, dict)]
    reasons = {str(d.get("reason")) for d in details if d.get("reason")}
    logger.warning(
        "Google API failed (HTTP %s, %s)", response.status_code, ",".join(sorted(reasons))[:100] or "no reason"
    )

    if "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in reasons:
        raise Unauthorized()
    # A quota of 0 means Google has not approved this project for the API.
    zero_quota = any(str((d.get("metadata") or {}).get("quota_limit_value")) == "0" for d in details)
    if zero_quota or "SERVICE_DISABLED" in reasons:
        raise GoogleError(
            "GOOGLE_API_NOT_APPROVED",
            "Your Google account is connected, but TickReply does not have access to the "
            "Google Business Profile API yet.",
            503,
        )
    if response.status_code == 429:
        raise GoogleError("GOOGLE_RATE_LIMITED", "Google is limiting requests. Please try again shortly.", 503)
    if response.status_code in (403, 404):
        raise GoogleError(
            "GOOGLE_PERMISSION_DENIED", "This Google account cannot access that business profile.", 403
        )
    raise GoogleError("GOOGLE_UNAVAILABLE", "Google could not complete the request. Please try again.")


async def _list(url: str, access_token: str, field: str, params: Dict[str, str]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    page_token = ""
    for _ in range(MAX_PAGES):
        query = {**params, "pageToken": page_token} if page_token else params
        response = await _send("GET", url, params=query, headers={"Authorization": f"Bearer {access_token}"})
        if response.status_code != 200:
            _raise_api_error(response)
        body = _json(response)
        items.extend(item for item in body.get(field) or [] if isinstance(item, dict))
        page_token = str(body.get("nextPageToken") or "")
        if not page_token:
            return items
    logger.warning("Google %s list truncated after %s pages", field, MAX_PAGES)
    return items


async def list_accounts(access_token: str) -> List[Dict[str, Any]]:
    return await _list(ACCOUNTS_URL, access_token, "accounts", {"pageSize": "20"})


async def list_locations(access_token: str, account: str) -> List[Dict[str, Any]]:
    if not ACCOUNT_NAME.match(account):
        raise ValueError("invalid account name")
    return await _list(
        LOCATIONS_URL.format(account=account),
        access_token,
        "locations",
        {"pageSize": "100", "readMask": "name,title,storefrontAddress"},
    )

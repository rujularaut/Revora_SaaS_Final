"""The browser session: a signed token in a cookie that no script can read.

* HttpOnly: a script injected into the page cannot steal the session.
* SameSite=Strict: the browser sends it only for requests made by our own site. The website
  and the API must therefore share a domain, such as app.example.com and api.example.com.
* Secure and the __Host- prefix outside development: only over https, and no other
  subdomain can set or replace it.
* A change also needs the REQUEST_HEADER, which another website cannot send without the
  permission of our CORS rules. See also app/core/http_security.py.

Scripts and tests may send the same token as "Authorization: Bearer" instead. A browser never
adds that header by itself, so it needs no such protection.
"""
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.http_security import SAFE_METHODS
from app.core.security import create_access_token, decode_claims
from app.models.auth_security import RevokedSession
from app.models.user import User

REQUEST_HEADER = ("X-Requested-With", "TickReply")

bearer_token = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def cookie_name() -> str:
    return "tickreply_session" if settings.is_local else "__Host-tickreply_session"


def _cookie_attributes() -> dict:
    return {"path": "/", "httponly": True, "samesite": "strict", "secure": not settings.is_local}


def start_session(response: Response, user: User, remember: bool = True) -> None:
    """Sign this browser in. Without `remember` it forgets the session when it is closed. The
    session ends after ACCESS_TOKEN_EXPIRE_MINUTES in any case, and is not extended."""
    lifetime = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token = create_access_token(
        subject=user.id,
        expires_delta=lifetime,
        claims={"sid": user.session_key, "jti": secrets.token_hex(16), "remember": remember},
    )
    response.set_cookie(
        cookie_name(), token, max_age=int(lifetime.total_seconds()) if remember else None, **_cookie_attributes()
    )


def end_session(response: Response) -> None:
    response.delete_cookie(cookie_name(), **_cookie_attributes())


def is_remembered(token: Optional[str]) -> bool:
    """For replacing a session by an equal one."""
    return bool(decode_claims(token or "").get("remember"))


def session_token(request: Request, bearer: Optional[str] = Depends(bearer_token)) -> Optional[str]:
    """The token of this request, from the header or else from the cookie."""
    if bearer:
        return bearer
    token = request.cookies.get(cookie_name())
    if token and request.method not in SAFE_METHODS and request.headers.get(REQUEST_HEADER[0]) != REQUEST_HEADER[1]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"detail": "This request did not come from TickReply.", "code": "CSRF_CHECK_FAILED"},
        )
    return token


async def revoke(db: AsyncSession, token: Optional[str]) -> None:
    """Signing out also ends the session on the server, so a copied token stops working."""
    claims = decode_claims(token or "")
    if not claims.get("jti"):
        return
    now = datetime.now(timezone.utc)
    await db.execute(delete(RevokedSession).where(RevokedSession.expires_at < now))
    await db.execute(
        insert(RevokedSession)
        .values(session_id=str(claims["jti"])[:64], expires_at=datetime.fromtimestamp(claims["exp"], timezone.utc))
        .on_conflict_do_nothing()
    )
    await db.commit()

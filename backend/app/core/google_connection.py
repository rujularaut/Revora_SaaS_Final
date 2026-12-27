"""Lifecycle of a business's Google connection: connect, refresh, expire, disconnect.

Every function takes the business or connection that the caller already resolved from
the signed-in user, so no identifier supplied by a client can reach another tenant.
"""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, Optional, TypeVar

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import google_client as google
from app.core.config import settings
from app.core.google_client import GoogleError
from app.core.security import keyed_hash
from app.core.token_crypto import TokenDecryptionError, decrypt, encrypt
from app.models.google import GoogleConnection, GoogleLocationLink, GoogleOAuthState
from app.models.location import Location, LocationStatus

logger = logging.getLogger(__name__)

CONNECTED = "connected"
NEEDS_RECONNECT = "needs_reconnect"

STATE_TTL = timedelta(minutes=10)
#: Google expires refresh tokens after 7 days while the OAuth app is in "Testing".
TESTING_REFRESH_TOKEN_TTL = timedelta(days=7)
#: How old a successful check may be before the status endpoint asks Google again.
VERIFY_AFTER = timedelta(minutes=5)

T = TypeVar("T")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _reconnect_error() -> GoogleError:
    # 409, not 401: the frontend treats 401 as "TickReply session expired".
    return GoogleError(
        "GOOGLE_RECONNECT_REQUIRED",
        "Your Google connection has expired or was revoked. Please reconnect your Google account.",
        409,
    )


async def get_connection(db: AsyncSession, business_id: int, lock: bool = False) -> Optional[GoogleConnection]:
    stmt = select(GoogleConnection).where(GoogleConnection.business_id == business_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return (await db.execute(stmt)).scalar_one_or_none()


async def _set_linked_location_status(db: AsyncSession, connection_id: int, status: str) -> None:
    linked = select(GoogleLocationLink.location_id).where(GoogleLocationLink.connection_id == connection_id)
    await db.execute(
        update(Location)
        .where(Location.id.in_(linked))
        .values(status=status)
        .execution_options(synchronize_session=False)
    )


# --- Connecting ---------------------------------------------------------------


async def start(db: AsyncSession, user_id: int, business_id: int) -> str:
    """Create a single-use OAuth attempt bound to this user; return the consent URL."""
    google.require_configuration()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    await db.execute(delete(GoogleOAuthState).where(GoogleOAuthState.expires_at < _now()))
    db.add(GoogleOAuthState(
        state_hash=keyed_hash("google-state", state),
        user_id=user_id,
        business_id=business_id,
        code_verifier_encrypted=encrypt(verifier),
        expires_at=_now() + STATE_TTL,
    ))
    await db.commit()
    return google.authorization_url(state, verifier)


async def complete(db: AsyncSession, user_id: int, business_id: int, code: str, state: str) -> None:
    """Finish an attempt started by this same user and store the encrypted tokens."""
    google.require_configuration()
    encrypted_verifier = (
        await db.execute(
            delete(GoogleOAuthState)
            .where(
                GoogleOAuthState.state_hash == keyed_hash("google-state", state),
                GoogleOAuthState.user_id == user_id,
                GoogleOAuthState.business_id == business_id,
                GoogleOAuthState.expires_at > _now(),
            )
            .returning(GoogleOAuthState.code_verifier_encrypted)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await db.commit()

    expired = GoogleError(
        "GOOGLE_AUTHORIZATION_EXPIRED", "This Google sign-in has expired. Please connect again.", 400
    )
    if not encrypted_verifier:
        raise expired
    try:
        tokens = await google.exchange_code(code, decrypt(encrypted_verifier))
    except (google.InvalidGrant, TokenDecryptionError):
        raise expired from None

    scopes = str(tokens.get("scope") or "")
    if google.BUSINESS_SCOPE not in scopes.split():
        raise GoogleError(
            "GOOGLE_SCOPE_MISSING",
            "TickReply needs permission to manage your Business Profile. Please connect again "
            "and tick that permission.",
            400,
        )
    if not tokens.get("refresh_token"):
        raise GoogleError(
            "GOOGLE_OFFLINE_ACCESS_MISSING", "Google did not grant lasting access. Please connect again.", 400
        )
    subject, email = google.identity_from(tokens)

    now = _now()
    if tokens.get("refresh_token_expires_in"):
        refresh_expires = now + timedelta(seconds=int(tokens["refresh_token_expires_in"]))
    elif settings.GOOGLE_OAUTH_TESTING_MODE:
        refresh_expires = now + TESTING_REFRESH_TOKEN_TTL
    else:
        refresh_expires = None
    values = {
        "google_subject": subject,
        "google_email": email,
        "refresh_token_encrypted": encrypt(tokens["refresh_token"]),
        "refresh_token_expires_at": refresh_expires,
        "scopes": scopes,
        "status": CONNECTED,
        "status_reason": None,
        "connected_at": now,
        **_access_token_values(tokens),
    }

    connection = await get_connection(db, business_id, lock=True)
    replaced: Optional[tuple] = None
    if connection is None:
        db.add(GoogleConnection(business_id=business_id, **values))
    else:
        if connection.google_subject != subject:
            # Links belong to the previous account's profiles.
            replaced = (connection.google_subject, connection.refresh_token_encrypted)
            await _remove_links(db, connection.id)
        else:
            await _set_linked_location_status(db, connection.id, LocationStatus.CONNECTED)
        for name, value in values.items():
            setattr(connection, name, value)
    await db.commit()

    # Not for a same-account reconnect: revoking the old token would end the new grant too.
    if replaced:
        await _revoke_unless_shared(db, *replaced)


def _access_token_values(tokens: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "access_token_encrypted": encrypt(tokens["access_token"]),
        "access_token_expires_at": _now() + timedelta(seconds=int(tokens.get("expires_in") or 0)),
        "last_verified_at": _now(),
    }


# --- Using the connection -----------------------------------------------------


async def _mark_needs_reconnect(db: AsyncSession, connection: GoogleConnection, reason: str) -> None:
    """Record a dead grant, unless the user reconnected while we were asking Google."""
    result = await db.execute(
        update(GoogleConnection)
        .where(
            GoogleConnection.id == connection.id,
            GoogleConnection.connected_at == connection.connected_at,
        )
        .values(status=NEEDS_RECONNECT, status_reason=reason)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount:
        await _set_linked_location_status(db, connection.id, LocationStatus.NEEDS_RECONNECT)
    await db.commit()


async def refresh(db: AsyncSession, connection: GoogleConnection) -> str:
    """Get a new access token. Only a definite refusal by Google marks the grant dead."""
    google.require_configuration()
    try:
        refresh_token = decrypt(connection.refresh_token_encrypted)
    except TokenDecryptionError:
        logger.error("Google token of connection %s cannot be decrypted; check the key", connection.id)
        raise _reconnect_error() from None
    try:
        tokens = await google.refresh_access_token(refresh_token)
    except google.InvalidGrant:
        await _mark_needs_reconnect(db, connection, "EXPIRED_OR_REVOKED")
        raise _reconnect_error() from None

    values = _access_token_values(tokens)
    if tokens.get("refresh_token"):
        values["refresh_token_encrypted"] = encrypt(tokens["refresh_token"])
    await db.execute(
        update(GoogleConnection)
        .where(
            GoogleConnection.id == connection.id,
            # Not replaced by a reconnect. The stored text itself also changes when the
            # encryption key is rotated, and a new refresh token must not get lost then.
            GoogleConnection.connected_at == connection.connected_at,
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return tokens["access_token"]


async def call(db: AsyncSession, business_id: int, operation: Callable[[str], Awaitable[T]]) -> T:
    """Run `operation(access_token)`, refreshing the token when needed."""
    google.require_configuration()
    connection = await get_connection(db, business_id)
    if connection is None:
        raise GoogleError("GOOGLE_NOT_CONNECTED", "Connect your Google account first.", 409)
    if connection.status != CONNECTED:
        raise _reconnect_error()

    if connection.access_token_expires_at > _now() + timedelta(minutes=1):
        try:
            return await operation(decrypt(connection.access_token_encrypted))
        except (google.Unauthorized, TokenDecryptionError):
            pass  # Revoked early or unreadable: a refresh settles whether the grant is alive.

    access_token = await refresh(db, connection)
    try:
        return await operation(access_token)
    except google.Unauthorized:
        current = await _reload(db, business_id)
        if current is not None:
            await _mark_needs_reconnect(db, current, "ACCESS_REJECTED")
        raise _reconnect_error() from None


async def _reload(db: AsyncSession, business_id: int) -> Optional[GoogleConnection]:
    """Read the row again: refresh() and concurrent requests write it behind the ORM."""
    stmt = select(GoogleConnection).where(GoogleConnection.business_id == business_id)
    return (await db.execute(stmt.execution_options(populate_existing=True))).scalar_one_or_none()


async def status(db: AsyncSession, business_id: int) -> Dict[str, Any]:
    """Connection state, confirmed with Google if the last check is not recent."""
    result: Dict[str, Any] = {
        "configured": not google.missing_configuration(),
        "status": "not_connected",
        "testing_mode": settings.GOOGLE_OAUTH_TESTING_MODE,
        "review_sync_available": settings.google_review_sync_enabled_for(business_id),
    }
    connection = await get_connection(db, business_id)
    if connection is None:
        return result

    verified, unusable = connection.status == CONNECTED, False
    last_check = connection.last_verified_at or connection.connected_at
    if connection.status == CONNECTED and _now() - last_check > VERIFY_AFTER:
        try:
            await refresh(db, connection)
        except GoogleError as err:
            # An outage does not prove the grant is dead: keep the last known state, unconfirmed.
            verified = False
            unusable = err.code == "GOOGLE_RECONNECT_REQUIRED"
        connection = await _reload(db, business_id)
        if connection is None:
            return result

    links = (
        await db.execute(
            select(GoogleLocationLink, Location.name)
            .join(Location, Location.id == GoogleLocationLink.location_id)
            .where(GoogleLocationLink.business_id == business_id)
            .order_by(GoogleLocationLink.id)
        )
    ).all()
    result.update(
        status=NEEDS_RECONNECT if unusable else connection.status,
        verified=verified,
        google_email=connection.google_email,
        connected_at=connection.connected_at,
        last_verified_at=connection.last_verified_at,
        refresh_token_expires_at=connection.refresh_token_expires_at,
        links=[
            {
                "location_id": link.location_id,
                "location_name": name,
                "google_location": link.google_location_name,
                "google_title": link.title,
                "review_sync_available": settings.google_review_sync_enabled_for(business_id, link.location_id),
                "reviews_sync_state": link.reviews_sync_state,
                "reviews_synced_at": link.reviews_synced_at,
                "reviews_sync_error": link.reviews_sync_error,
            }
            for link, name in links
        ],
    )
    return result


# --- Disconnecting ------------------------------------------------------------


async def _remove_links(db: AsyncSession, connection_id: int) -> None:
    await _set_linked_location_status(db, connection_id, LocationStatus.NOT_CONNECTED)
    await db.execute(
        delete(GoogleLocationLink)
        .where(GoogleLocationLink.connection_id == connection_id)
        .execution_options(synchronize_session=False)
    )


async def _revoke_unless_shared(db: AsyncSession, subject: str, refresh_token_encrypted: str) -> bool:
    """Google revokes per user and app, so skip it if another business uses that account."""
    shared = (
        await db.execute(select(GoogleConnection.id).where(GoogleConnection.google_subject == subject).limit(1))
    ).scalar_one_or_none()
    if shared is not None:
        return False
    try:
        return await google.revoke(decrypt(refresh_token_encrypted))
    except TokenDecryptionError:
        return False


async def disconnect(db: AsyncSession, business_id: int) -> bool:
    """Delete the tokens and links, then revoke at Google. Returns whether that worked."""
    connection = await get_connection(db, business_id, lock=True)
    if connection is None:
        return True
    subject, token = connection.google_subject, connection.refresh_token_encrypted
    await _remove_links(db, connection.id)
    await db.delete(connection)
    await db.commit()
    return await _revoke_unless_shared(db, subject, token)

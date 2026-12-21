"""Database-backed fixed-window rate limiting, shared by all workers."""
import ipaddress
import math
import random
from datetime import datetime, timedelta, timezone
from typing import Tuple

from fastapi import HTTPException, Request, status
from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert

from app.core.database import AsyncSessionLocal
from app.core.security import keyed_hash
from app.models.auth_security import RateLimitCounter

#: (scope, identifier, max requests, window in seconds)
Limit = Tuple[str, str, int, int]


def client_ip(request: Request) -> str:
    """Address to limit by. Forwarded headers are client-controlled, so they are not read
    here: uvicorn applies them, and only from proxies listed in --forwarded-allow-ips."""
    host = request.client.host if request.client else "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if address.version == 6 and not address.ipv4_mapped:
        # One subscriber controls a whole /64, so single IPv6 addresses mean nothing.
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(getattr(address, "ipv4_mapped", None) or address)


def _key(scope: str, identifier: str) -> str:
    return keyed_hash("rate-limit", f"{scope}:{identifier}")


async def enforce(*limits: Limit) -> None:
    """Count this request against each limit in order; raise 429 at the first one exceeded.

    Order them from the caller's own (IP) to shared ones (email, phone): a blocked caller
    then cannot use up the shared limits and lock the real owner out.

    Uses its own transaction so the count survives a rollback of the request.
    """
    now = datetime.now(timezone.utc)
    retry_after = 0
    async with AsyncSessionLocal() as db:
        if random.random() < 0.01:
            await db.execute(delete(RateLimitCounter).where(RateLimitCounter.expires_at < now))
            await db.commit()
        # One short transaction per counter: no row locks are held across counters.
        for scope, identifier, maximum, window in limits:
            stmt = insert(RateLimitCounter).values(
                key=_key(scope, identifier), count=1, expires_at=now + timedelta(seconds=window)
            )
            expired = RateLimitCounter.expires_at <= now
            stmt = stmt.on_conflict_do_update(
                index_elements=[RateLimitCounter.key],
                set_={
                    "count": case((expired, 1), else_=RateLimitCounter.count + 1),
                    "expires_at": case((expired, stmt.excluded.expires_at), else_=RateLimitCounter.expires_at),
                },
            ).returning(RateLimitCounter.count, RateLimitCounter.expires_at)
            count, expires_at = (await db.execute(stmt)).one()
            await db.commit()
            if count > maximum:
                retry_after = max(math.ceil((expires_at - now).total_seconds()), 1)
                break

    if retry_after:
        minutes = math.ceil(retry_after / 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts. Please try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(retry_after)},
        )


async def enforce_ai(business_id: int) -> None:
    """Shared by everything that asks an AI provider: each request costs money."""
    await enforce(("ai", str(business_id), 60, 3600))


async def reset(scope: str, identifier: str) -> None:
    """Forget a counter, e.g. after a successful login."""
    async with AsyncSessionLocal() as db:
        await db.execute(delete(RateLimitCounter).where(RateLimitCounter.key == _key(scope, identifier)))
        await db.commit()

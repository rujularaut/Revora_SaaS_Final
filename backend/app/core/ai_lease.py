"""One AI draft at a time for each new review and each revision of a review, also with several workers:
each call costs money.

The lease is a row of rate_limit_counters, the table for short-lived state that all workers share:
`count` holds the number of the holder and `expires_at` the end. No database connection is kept
while the AI writes. A worker that dies leaves its row behind; it counts for nothing once it has
expired. The clock is that of the database, because those of the workers may differ.
"""
import asyncio
import logging
import secrets
import time
from datetime import timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.ai import longest_generation_seconds
from app.core.database import AsyncSessionLocal
from app.core.rate_limit import _key
from app.models.auth_security import RateLimitCounter

logger = logging.getLogger(__name__)

POLL_SECONDS = 0.5
#: For everything around the AI call: the request limit before it, and saving the draft after it.
MARGIN_SECONDS = 30


def lease_seconds() -> float:
    return longest_generation_seconds() + MARGIN_SECONDS


def lease_key(review_id: int, revision: tuple) -> str:
    return _key("ai-draft", f"{review_id}:{revision!r}")


def new_review_key(business_id: int, request_id: UUID) -> str:
    """A review that is not saved yet is known by the id that its form sends. The same text is no
    sign of the same review."""
    return _key("ai-new-review", f"{business_id}:{request_id}")


async def _claim(key: str) -> Optional[int]:
    """The number of the new holder, or None while somebody else holds the lease."""
    holder = secrets.randbelow(2**31 - 1) + 1
    stmt = insert(RateLimitCounter).values(
        key=key, count=holder, expires_at=func.now() + timedelta(seconds=lease_seconds()))
    stmt = stmt.on_conflict_do_update(
        index_elements=[RateLimitCounter.key],
        set_={"count": stmt.excluded.count, "expires_at": stmt.excluded.expires_at},
        where=RateLimitCounter.expires_at <= func.now(),
    ).returning(RateLimitCounter.count)
    async with AsyncSessionLocal() as db:
        claimed = (await db.execute(stmt)).scalar_one_or_none()
        await db.commit()
    return claimed


async def _is_held(key: str) -> Optional[bool]:
    """False if the lease has expired, None if it was released."""
    async with AsyncSessionLocal() as db:
        return (await db.execute(
            select(RateLimitCounter.expires_at > func.now()).where(RateLimitCounter.key == key)
        )).scalar_one_or_none()


async def acquire(key: str) -> Optional[int]:
    """The number of the holder, for `release`. If somebody else was writing, wait for them and
    return None: this request must then use their result, or not ask the AI either. Only a lease
    whose holder disappeared is taken over."""
    give_up = time.monotonic() + lease_seconds() + POLL_SECONDS * 2
    while (holder := await _claim(key)) is None:
        while held := await _is_held(key):
            if time.monotonic() >= give_up:
                return None
            await asyncio.sleep(POLL_SECONDS)
        if held is None:
            return None
        logger.warning("An AI lease expired without being released.")
    return holder


async def _release(key: str, holder: int) -> None:
    try:
        async with AsyncSessionLocal() as db:
            # Not the lease of somebody who took over.
            await db.execute(
                delete(RateLimitCounter).where(RateLimitCounter.key == key, RateLimitCounter.count == holder))
            await db.commit()
    except (SQLAlchemyError, OSError) as err:
        # The result is saved or refused already, and the lease ends by itself.
        logger.warning("An AI lease could not be released (%s).", type(err).__name__)


async def release(key: str, holder: int) -> None:
    """Also completes if the request itself is being cancelled."""
    await asyncio.shield(asyncio.ensure_future(_release(key, holder)))

"""The permanent record of what administrators did, and of who tried to without being one.

An entry says who, what, on which record, when and with what result. Never add free text,
request bodies, names, passwords, tokens or review content. The database itself refuses to
change or delete entries (see the migration), and no endpoint offers it.
"""
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator, Callable, Optional

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.rate_limit import enforce
from app.models.admin import AdminAuditEvent

logger = logging.getLogger(__name__)

SUCCESS = "success"
UNCHANGED = "unchanged"  # The request was valid, but everything already was that way.
REFUSED = "refused"  # Not allowed, or not possible.
FAILED = "failed"  # An error; nothing was changed.


@dataclass
class Entry:
    actor_id: Optional[int]
    action: str
    target_type: Optional[str] = None
    target_id: Optional[str] = None
    outcome: str = SUCCESS

    def row(self, outcome: Optional[str] = None) -> AdminAuditEvent:
        return AdminAuditEvent(
            actor_id=self.actor_id,
            action=self.action,
            target_type=self.target_type,
            target_id=None if self.target_id is None else str(self.target_id)[:100],
            outcome=outcome or self.outcome,
        )


async def record(entry: Entry) -> None:
    """Write an entry that does not belong to a change in the database."""
    async with AsyncSessionLocal() as db:
        db.add(entry.row())
        await db.commit()


@asynccontextmanager
async def audited(
    db: AsyncSession, actor_id: int, action: str, target_type: str, target_id: Optional[object] = None
) -> AsyncIterator[Entry]:
    """Commits the change made inside together with its entry: neither can exist without the
    other. If the change is refused or fails, it is rolled back and that is recorded instead."""
    entry = Entry(actor_id, action, target_type, target_id)
    try:
        yield entry
        db.add(entry.row())
        await db.commit()
    except Exception as exc:
        await db.rollback()
        try:
            entry.outcome = REFUSED if isinstance(exc, HTTPException) else FAILED
            await record(entry)
        except Exception as err:
            logger.error("Audit entry %s could not be written: %s", action, type(err).__name__)
        raise


async def record_refused_access(user_id: int, endpoint: str) -> None:
    """An ordinary user called an administrator endpoint. Limited, so that nobody can fill
    the table; the request itself is refused in any case."""
    try:
        await enforce(("admin-refused", str(user_id), 20, 3600))
    except HTTPException:
        return
    await record(Entry(user_id, "admin.access", "endpoint", endpoint, REFUSED))


def after_response(entry: Entry) -> Callable:
    """For failed logins: waiting for the database here would show, by the time it takes,
    which addresses belong to administrators."""
    async def run() -> None:
        try:
            await record(entry)
        except Exception as err:
            logger.error("Audit entry %s could not be written: %s", entry.action, type(err).__name__)
    return run

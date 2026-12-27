"""Copies the Google reviews of ONE linked location into the reviews table.

A synchronization counts as successful only if Google's whole listing was read and understood.
Eligible reviews and its outcome are saved together, so a failure leaves stored reviews unchanged.

It never deletes a review, generates text, sends a message or publishes a reply.
"""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import delete, or_, select, update

from app.core import google_reviews, rate_limit
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.google_client import GoogleError
from app.core.google_reviews import GoogleReview
from app.core.subscription import count_reviews, get_entitlement, locations_in_plan, lock_business, reviews_used
from app.models.business import Business
from app.models.google import REVIEWS_SYNC_ABANDONED_AFTER, GoogleConnection, GoogleLocationLink
from app.models.location import Location
from app.models.review import Review
from app.models.user import User

logger = logging.getLogger(__name__)

#: For reading the whole listing, in seconds.
MAX_DURATION = 300
#: How often the whole listing is read if it is not complete. Google's known issue of
#: 2026-06-17: "some reviews may be missing from page 2 onwards", occasionally.
LISTING_ATTEMPTS = 3
#: A synchronization older than this died with its process; another may take over.
ABANDONED_AFTER = REVIEWS_SYNC_ABANDONED_AFTER
GOOGLE_REVIEW_RETENTION_DAYS = 30
RETENTION_INTERVAL_SECONDS = 24 * 60 * 60

ANONYMOUS = "Google user"


@dataclass(frozen=True)
class SyncResult:
    location_id: int
    started_at: datetime
    finished_at: datetime
    total: int  # Reviews on Google; includes reviews skipped by the plan allowance
    created: int
    updated: int
    unchanged: int
    skipped: int
    skipped_reason: Optional[str]
    #: Stored earlier but not in this listing. Kept, and no longer confirmed by Google.
    not_returned: int
    #: Retained for compatibility; reviews are no longer excluded based on link date.
    not_imported: int = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def sync_location(business_id: int, location_id: int, review_limit: int) -> SyncResult:
    """Synchronize a location of this business. The caller takes `business_id` from the
    signed-in user. Uses its own sessions: none is open while waiting for Google."""
    if not settings.google_review_sync_enabled_for(business_id, location_id):
        raise GoogleError("GOOGLE_SYNC_DISABLED", "Copying reviews from Google is not available yet.", 503)
    link = await _claim(business_id, location_id)
    started_at = link.reviews_sync_started_at
    try:
        try:
            async with asyncio.timeout(MAX_DURATION):
                reviews = await _fetch(link)
        except TimeoutError:
            raise GoogleError(
                "GOOGLE_TIMEOUT", "Reading the reviews took too long. Please try again.", 504
            ) from None
        return await _store(link, started_at, reviews, review_limit)
    except GoogleError as err:
        await _record_failure(link.id, started_at, err.code)
        raise
    except Exception as err:
        # Only the type: database errors can quote the review.
        logger.error("Review synchronization of link %s failed: %s", link.id, type(err).__name__)
        await _record_failure(link.id, started_at, "SYNC_FAILED")
        raise GoogleError("SYNC_FAILED", "The reviews could not be synchronized. Please try again.", 500) from None
    except asyncio.CancelledError:
        await asyncio.shield(_record_failure(link.id, started_at, "SYNC_INTERRUPTED"))
        raise


async def _claim(business_id: int, location_id: int) -> GoogleLocationLink:
    """Mark the synchronization as running, unless one already is."""
    own_link = (GoogleLocationLink.business_id == business_id, GoogleLocationLink.location_id == location_id)
    now = _now()
    async with AsyncSessionLocal() as db:
        link = (
            await db.execute(
                update(GoogleLocationLink)
                .where(
                    *own_link,
                    or_(
                        GoogleLocationLink.reviews_sync_started_at.is_(None),
                        GoogleLocationLink.reviews_sync_finished_at.is_not(None),
                        GoogleLocationLink.reviews_sync_started_at < now - ABANDONED_AFTER,
                    ),
                )
                .values(reviews_sync_started_at=now, reviews_sync_finished_at=None, reviews_sync_error=None)
                .returning(GoogleLocationLink)
                .execution_options(synchronize_session=False)
            )
        ).scalar_one_or_none()
        await db.commit()
        if link is not None:
            return link
        exists = (await db.execute(select(GoogleLocationLink.id).where(*own_link))).scalar_one_or_none()
    if exists is None:
        # The same answer for another business's location as for one that does not exist.
        raise GoogleError("GOOGLE_LOCATION_NOT_LINKED", "Location is not linked to Google.", 404)
    raise GoogleError("SYNC_ALREADY_RUNNING", "The reviews of this location are already being synchronized.", 409)


async def _record_failure(link_id: int, started_at: datetime, code: str) -> None:
    """Keeps reviews_synced_at, the last success. Does nothing if someone else took over."""
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(GoogleLocationLink)
                .where(GoogleLocationLink.id == link_id, GoogleLocationLink.reviews_sync_started_at == started_at)
                .values(reviews_sync_finished_at=_now(), reviews_sync_error=code)
                .execution_options(synchronize_session=False)
            )
            await db.commit()
    except Exception as err:
        # It then looks unfinished, never successful, until ABANDONED_AFTER.
        logger.error("Could not record the failed synchronization of link %s: %s", link_id, type(err).__name__)


# --- Reading ------------------------------------------------------------------


def _incomplete(link: GoogleLocationLink, what: str) -> GoogleError:
    logger.error("Incomplete Google review listing for link %s: %s", link.id, what)
    return GoogleError(
        "GOOGLE_INCOMPLETE", "Google did not return all reviews. Nothing was changed; please try again."
    )


async def _fetch(link: GoogleLocationLink) -> List[GoogleReview]:
    """Every review on Google, or a GoogleError. Never a part of them."""
    problem = ""
    for _ in range(LISTING_ATTEMPTS):
        reviews, problem = await _read_listing(link)
        if not problem:
            return reviews
        logger.warning("Google review listing for link %s is not complete: %s", link.id, problem)
    raise _incomplete(link, problem)


async def _read_listing(link: GoogleLocationLink) -> Tuple[List[GoogleReview], str]:
    """The listing, and why it is not complete ("" if it is)."""
    found: Dict[str, GoogleReview] = {}
    totals = []
    async for page in google_reviews.review_pages(link):
        if page.skipped:
            raise _incomplete(link, f"{page.skipped} unreadable reviews")
        if page.total_count is not None:
            totals.append(page.total_count)
        for review in page.reviews:
            # A review changed while we read may be listed twice. Keep the newest version.
            known = found.get(review.review_id)
            if known is None or review.updated_at >= known.updated_at:
                found[review.review_id] = review
    if found and not totals:
        raise _incomplete(link, "no total count")
    # The lowest count, because reviews can be added or removed while we read.
    if totals and len(found) < min(totals):
        return [], f"{len(found)} of {min(totals)} reviews"
    # After a removal the others move up, possibly from a page we did not read yet to one we
    # did. The removed review then makes up for the missed one, and the count looks right.
    if totals != sorted(totals):
        return [], "reviews were removed while reading"
    return list(found.values()), ""


# --- Storing ------------------------------------------------------------------


def _clean(text: str) -> str:
    """PostgreSQL cannot store NUL characters or halves of surrogate pairs."""
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def _google_values(review: GoogleReview) -> Dict[str, Any]:
    """The columns that Google decides."""
    name = _clean(review.reviewer_name or "").strip() or ANONYMOUS
    reply = review.reply
    return {
        "reviewer_name": name,
        "avatar_initials": "".join(part[0].upper() for part in name.split()[:2])[:10],
        "rating": review.rating,
        "text": _clean(review.comment),
        "review_date": f"{review.created_at.day} {review.created_at:%b %Y}",
        "google_created_at": review.created_at,
        "google_updated_at": review.updated_at,
        "google_reply_text": _clean(reply.comment) if reply else None,
        "google_reply_updated_at": reply.updated_at if reply else None,
        "google_reply_state": reply.state if reply else None,
        "google_reply_violation": _clean(reply.violation) if reply and reply.violation else None,
        "google_removed_at": None,
    }


def _apply(row: Review, review: GoogleReview) -> bool:
    """Update `row`; return whether Google's content changed. The user's decision, the draft
    and the approved reply are never touched."""
    values = _google_values(review)
    if (row.rating, row.text) != (values["rating"], values["text"]):
        # Not even an estimate from the rating: see app/core/review_metrics.py.
        row.sentiment = "Not assessed"
        row.sentiment_source = row.sentiment_score = row.sentiment_confidence = None

    changed = False
    for name, value in values.items():
        if getattr(row, name) != value:
            setattr(row, name, value)
            changed = True

    if row.user_action == "Pending":
        # Someone may have replied on Google itself. A rejected or unmoderated reply is not public.
        public = review.reply is not None and review.reply.state in (None, "APPROVED")
        row.reply_status = "Posted" if public else "Waiting"
    return changed


async def _store(
    link: GoogleLocationLink, started_at: datetime, reviews: List[GoogleReview], review_limit: int
) -> SyncResult:
    """Save the new and changed reviews and the success in one transaction.

    Every new unique review consumes the existing monthly allowance. Existing reviews can still
    be updated at the limit; reviews beyond the remaining allowance are reported as skipped.
    """
    async with AsyncSessionLocal() as db:
        # Serialize review allowance updates before taking the location/link/review locks.
        await lock_business(db, link.business_id)
        await db.execute(select(Location.id).where(Location.id == link.location_id).with_for_update(key_share=True, read=True))
        # Locked: unlinking, or a takeover of this synchronization, waits until we are done.
        current: Optional[GoogleLocationLink] = (
            await db.execute(
                select(GoogleLocationLink)
                .where(GoogleLocationLink.id == link.id, GoogleLocationLink.reviews_sync_started_at == started_at)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if current is None:
            raise GoogleError(
                "GOOGLE_LINK_CHANGED", "The Google link changed during synchronization. Please try again.", 409
            )

        rows = await db.execute(
            select(Review)
            .where(
                Review.business_id == link.business_id,
                Review.google_location_name == link.google_location_name,
                Review.google_review_id.is_not(None),
            )
            .order_by(Review.id)
            .with_for_update()
        )
        stored = {row.google_review_id: row for row in rows.scalars()}

        remaining = max(0, review_limit - await reviews_used(db, link.business_id))
        prioritized_ids = [
            review.review_id
            for review in sorted(reviews, key=lambda item: item.created_at, reverse=True)
            if review.review_id not in stored
        ][:remaining]
        new_to_import = set(prioritized_ids)
        created = updated = skipped = 0
        for review in sorted(reviews, key=lambda r: r.created_at):  # The inbox shows the highest id first
            row = stored.get(review.review_id)
            if row is None:
                if review.review_id not in new_to_import:
                    skipped += 1
                    continue
                created += 1
                row = Review(
                    business_id=link.business_id,
                    google_location_name=link.google_location_name,
                    google_review_id=review.review_id,
                    user_action="Pending",
                )
                db.add(row)
                _apply(row, review)
            else:
                updated += _apply(row, review)
            # The profile may have been linked to another location of the business before.
            row.location_id = link.location_id
            # When we asked, not when we saved: Google's 30-day storage limit counts from here.
            row.google_synced_at = started_at

        await count_reviews(db, link.business_id, created)
        current.reviews_sync_error = "REVIEW_LIMIT_REACHED" if skipped else None
        current.reviews_sync_finished_at = current.reviews_synced_at = finished_at = _now()
        await db.commit()

    result = SyncResult(
        location_id=link.location_id,
        started_at=started_at,
        finished_at=finished_at,
        total=len(reviews),
        created=created,
        updated=updated,
        unchanged=len(reviews) - created - updated - skipped,
        skipped=skipped,
        skipped_reason="REVIEW_LIMIT_REACHED" if skipped else None,
        not_returned=len(stored.keys() - {r.review_id for r in reviews}),
    )
    logger.info(
        "Synchronized link %s: %s reviews, %s new, %s changed, %s skipped, %s not returned",
        link.id, result.total, created, updated, skipped, result.not_returned,
    )
    return result


async def expire_google_reviews(now: Optional[datetime] = None) -> int:
    """Delete expired Google review rows and database-cascaded derived records, never manual reviews."""
    cutoff = (now or _now()) - timedelta(days=GOOGLE_REVIEW_RETENTION_DAYS)
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            delete(Review).where(
                Review.google_review_id.is_not(None),
                Review.google_synced_at.is_not(None),
                Review.google_synced_at < cutoff,
            )
        )
        await db.commit()
        deleted = result.rowcount or 0
    if deleted:
        logger.info("Expired %s Google reviews", deleted)
    return deleted


async def run_retention_cleanup() -> None:
    """Enforce the 30-day content limit on startup and once each day."""
    while True:
        try:
            await expire_google_reviews()
        except Exception as err:
            logger.error("Google review retention cleanup failed: %s", type(err).__name__)
        await asyncio.sleep(RETENTION_INTERVAL_SECONDS)


async def poll_pilot_once() -> Optional[SyncResult]:
    """Poll only the configured business/location, while its plan and location remain eligible."""
    if (
        not settings.GOOGLE_REVIEW_SYNC_PILOT_ENABLED
        or not settings.is_local
        or not settings.GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS
    ):
        return None

    business_id = settings.GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID
    location_id = settings.GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID
    if business_id is None or location_id is None:
        return None

    async with AsyncSessionLocal() as db:
        link = (
            await db.execute(
                select(GoogleLocationLink)
                .join(GoogleConnection, GoogleConnection.id == GoogleLocationLink.connection_id)
                .where(
                    GoogleLocationLink.business_id == business_id,
                    GoogleLocationLink.location_id == location_id,
                    GoogleConnection.status == "connected",
                )
            )
        ).scalar_one_or_none()
        business = await db.get(Business, business_id)
        user = await db.get(User, business.user_id) if business is not None else None
        if link is None or user is None:
            return None
        entitlement = await get_entitlement(db, user)
        if not entitlement.has_access or location_id not in await locations_in_plan(db, business_id, entitlement):
            logger.info("Skipped Google review polling because pilot plan/location eligibility is absent")
            return None
        review_limit = entitlement.plan.reviews_limit

    try:
        await rate_limit.enforce(("google-review-sync", str(business_id), 10, 600))
        result = await sync_location(business_id, location_id, review_limit)
    except GoogleError as err:
        logger.warning("Google review polling failed for pilot location: %s", err.code)
        return None
    except HTTPException as err:
        logger.warning("Google review polling was rate limited: %s", err.status_code)
        return None

    logger.info(
        "Google review pilot poll completed: %s imported, %s skipped",
        result.created, result.skipped,
    )
    return result


async def run_pilot_polling() -> None:
    """Run the allowlisted polling fallback; no Pub/Sub or other Google workflow is invoked."""
    interval = settings.GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS
    while True:
        await asyncio.sleep(interval)
        try:
            await poll_pilot_once()
        except Exception as err:
            logger.error("Google review pilot polling failed: %s", type(err).__name__)

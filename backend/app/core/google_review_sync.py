"""Copies the Google reviews of ONE linked location into the reviews table.

A synchronization counts as successful only if Google's whole listing was read, understood
and stored. Everything is read first and then saved in one transaction together with the
success itself, so a failure leaves the stored reviews exactly as they were.

It never deletes a review, generates text, sends a message or publishes a reply.
"""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_, select, update

from app.core import google_reviews
from app.core.database import AsyncSessionLocal
from app.core.gemini_client import sentiment_from_rating
from app.core.google_client import GoogleError
from app.core.google_reviews import GoogleReview
from app.models.google import GoogleLocationLink
from app.models.review import Review

logger = logging.getLogger(__name__)

#: For reading the whole listing, in seconds.
MAX_DURATION = 300
#: A synchronization older than this died with its process; another may take over.
ABANDONED_AFTER = timedelta(minutes=15)

ANONYMOUS = "Google user"


@dataclass(frozen=True)
class SyncResult:
    location_id: int
    started_at: datetime
    finished_at: datetime
    total: int  # Reviews on Google; the sum of the next three
    created: int
    updated: int
    unchanged: int
    #: Stored earlier but not in this listing. Kept, and no longer confirmed by Google.
    not_returned: int


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def sync_location(business_id: int, location_id: int) -> SyncResult:
    """Synchronize a location of this business. The caller takes `business_id` from the
    signed-in user. Uses its own sessions: none is open while waiting for Google."""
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
        return await _store(link, started_at, reviews)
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
        raise _incomplete(link, f"{len(found)} of {min(totals)} reviews")
    return list(found.values())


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
        # No AI here: the same estimate that is used whenever AI is unavailable.
        sentiment = sentiment_from_rating(review.rating)
        row.sentiment, row.sentiment_source = sentiment.sentiment, sentiment.source
        row.sentiment_score, row.sentiment_confidence = sentiment.score, sentiment.confidence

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


async def _store(link: GoogleLocationLink, started_at: datetime, reviews: List[GoogleReview]) -> SyncResult:
    """Save all reviews and the success in one transaction."""
    async with AsyncSessionLocal() as db:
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
            .with_for_update()
        )
        stored = {row.google_review_id: row for row in rows.scalars()}

        created = updated = 0
        for review in sorted(reviews, key=lambda r: r.created_at):  # The inbox shows the highest id first
            row = stored.get(review.review_id)
            if row is None:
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

        current.reviews_sync_finished_at = current.reviews_synced_at = finished_at = _now()
        await db.commit()

    result = SyncResult(
        location_id=link.location_id,
        started_at=started_at,
        finished_at=finished_at,
        total=len(reviews),
        created=created,
        updated=updated,
        unchanged=len(reviews) - created - updated,
        not_returned=len(stored.keys() - {r.review_id for r in reviews}),
    )
    logger.info(
        "Synchronized link %s: %s reviews, %s new, %s changed, %s not returned",
        link.id, result.total, created, updated, result.not_returned,
    )
    return result

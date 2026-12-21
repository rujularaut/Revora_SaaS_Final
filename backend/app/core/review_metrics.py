"""Which numbers may be calculated from stored reviews, and how.

Google's Business Profile API policy says that stored content "cannot be manipulated or
aggregated in any way". Whether that covers showing owners totals of their own reviews is an
open question to Google. Until it is answered in writing, totals are unavailable (None) wherever
Google reviews are involved, also when they would only be calculated on request.

Labelling them with a sentiment is an open question as well: they get none.

What people did in TickReply, such as approving a reply, is not Google content.
"""
from typing import Any, Dict, Iterable, Optional, Set

from sqlalchemy import select, union
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.google import GoogleLocationLink
from app.models.review import Review


async def locations_without_totals(db: AsyncSession, business_id: Optional[int] = None) -> Set[int]:
    """Locations that are linked to Google or have reviews from it. For a linked one, the total
    of the manually added reviews alone would look like the total on Google."""
    if settings.GOOGLE_REVIEW_AGGREGATION_ALLOWED:
        return set()
    linked = select(GoogleLocationLink.location_id)
    imported = select(Review.location_id).where(Review.google_review_id.is_not(None))
    if business_id is not None:
        linked = linked.where(GoogleLocationLink.business_id == business_id)
        imported = imported.where(Review.business_id == business_id)
    return set((await db.execute(union(linked, imported))).scalars())


def sentiment_label(review: Review) -> Optional[str]:
    """None for Google reviews, also if an earlier version stored a label."""
    return None if review.google_review_id else review.sentiment


def is_negative(review: Review) -> bool:
    """The same rule as the list of alerts."""
    return review.rating <= 2 or sentiment_label(review) == "Negative"


def review_totals(reviews: Iterable[Review], available: bool = True) -> Dict[str, Any]:
    """The totals of `reviews`, or None for each of them. No reviews have no rating."""
    if not available:
        return dict.fromkeys(("total_reviews", "rating", "pending_replies", "negative_reviews"))
    reviews = list(reviews)
    return {
        "total_reviews": len(reviews),
        "rating": round(sum(r.rating for r in reviews) / len(reviews), 2) if reviews else None,
        "pending_replies": sum(1 for r in reviews if r.awaiting_reply),
        "negative_reviews": sum(1 for r in reviews if is_negative(r)),
    }

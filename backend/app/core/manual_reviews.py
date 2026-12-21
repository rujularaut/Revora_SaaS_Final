"""Reviews that customers add themselves: feedback they got in person, by phone and so on.

They are kept apart from Google's. Google's policy limits storing its content, so copying a Google
review into the form must not become a way around that: Google is no choice of source, the customer
has to confirm where the review is from, and texts with obvious traces of Google are refused. No
program can recognise every copied text; the confirmation is what the rest relies on.
"""
import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.exceptions import coded_error
from app.core.gemini_client import sentiment_from_rating
from app.models.location import Location
from app.models.review import Review
from app.schemas.review import ManualReviewCreate, ManualReviewUpdate

#: Links to Google's reviews and maps, and what Google adds to translated reviews.
_GOOGLE_TRACES = re.compile(
    r"maps\.app\.goo\.gl|goo\.gl/maps|\bg\.page/|\bg\.co/|\bmaps\.google\.|\bgoogle\.[a-z.]{2,6}/maps"
    r"|search\.google\.com/local|\(translated by google\)",
    re.IGNORECASE,
)


async def limit_changes(business_id: int) -> None:
    """Adding, changing and deleting count together."""
    await rate_limit.enforce(("manual-review", str(business_id), 120, 600))


def refuse_google_content(req: ManualReviewUpdate) -> None:
    if _GOOGLE_TRACES.search(req.reviewer_name) or _GOOGLE_TRACES.search(req.text):
        raise coded_error(
            422, "GOOGLE_CONTENT_NOT_ALLOWED",
            "This looks like a review from Google. Those cannot be added by hand; only add feedback you received yourself.",
        )


def initials(name: str) -> str:
    return "".join(part[0].upper() for part in name.split()[:2])[:10]


def _values(req: ManualReviewUpdate) -> dict:
    return {
        "location_id": req.location_id,
        "reviewer_name": req.reviewer_name,
        "avatar_initials": initials(req.reviewer_name),
        "rating": req.rating,
        "text": req.text,
        "manual_date": req.review_date,
        "manual_source": req.source,
    }


def new_review(req: ManualReviewCreate, business_id: int, **values) -> Review:
    return Review(
        business_id=business_id,
        manual_request_id=str(req.request_id) if req.request_id else None,
        **_values(req),
        **values,
    )


def apply(review: Review, req: ManualReviewUpdate) -> None:
    """The decision and the drafted or approved reply stay. A changed review loses the sentiment
    that was found in the old one; the stars give a new one, without asking the AI."""
    if (review.rating, review.text) != (req.rating, req.text):
        sentiment = sentiment_from_rating(req.rating)
        review.sentiment = sentiment.sentiment
        review.sentiment_source = sentiment.source
        review.sentiment_score = sentiment.score
        review.sentiment_confidence = sentiment.confidence
    for name, value in _values(req).items():
        setattr(review, name, value)


async def saved_before(db: AsyncSession, business_id: int, req: ManualReviewCreate) -> Optional[Review]:
    """The review that an earlier request with this id saved."""
    if req.request_id is None:
        return None
    review = (await db.execute(
        select(Review)
        .where(Review.business_id == business_id, Review.manual_request_id == str(req.request_id))
        .options(*Review.with_details())
    )).scalar_one_or_none()
    if review is not None and any(getattr(review, name) != value for name, value in _values(req).items()):
        # Answering with the saved one would claim that the changes were saved.
        raise coded_error(
            409, "REVIEW_ALREADY_SAVED",
            "This review was already saved, without your latest changes. Open it in the inbox to change it.",
        )
    return review


async def own_location(db: AsyncSession, business_id: int, location_id: int, lock: bool = False) -> Location:
    """`lock` keeps it from being deleted until the review is stored."""
    stmt = select(Location).where(Location.id == location_id, Location.business_id == business_id)
    if lock:
        stmt = stmt.with_for_update(key_share=True, read=True)
    location = (await db.execute(stmt)).scalar_one_or_none()
    if location is None:
        raise coded_error(404, "NOT_FOUND", "Specified business location not found.")
    return location


async def own_manual_review(db: AsyncSession, business_id: int, review_id: int) -> Review:
    """Locked, so that a decision or a second change cannot interleave."""
    review = (await db.execute(
        select(Review)
        .where(Review.id == review_id, Review.business_id == business_id)
        .options(*Review.with_details())
        .with_for_update()
    )).scalar_one_or_none()
    if review is None:
        raise coded_error(404, "NOT_FOUND", "Review not found")
    if review.google_review_id is not None:
        raise coded_error(
            403, "GOOGLE_REVIEW_READ_ONLY", "This review is from Google, so it cannot be changed or deleted here."
        )
    return review

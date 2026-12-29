from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select

from app.core.database import get_db
from app.core.review_metrics import locations_without_totals, review_totals, sentiment_label
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.business import Business
from app.models.location import Location, LocationStatus
from app.models.review import Review
from app.models.settings import AISettings, WhatsAppSettings
from app.models.whatsapp_alert import OPEN_ALERT_STATES, WhatsAppReviewAlert

router = APIRouter(prefix="/analytics", tags=["analytics"])


# Seeded defaults for AISettings, mirroring app.models.settings.AISettings. Merely
# *having* an AI settings row proves nothing: GET /settings/ai creates one with
# exactly these defaults the first time the page is opened. Real customisation is a
# deviation from them.
_AI_SETTINGS_DEFAULTS = {
    "default_tone": "Warm",
    "custom_instructions": (
        "Always thank customers warmly, keep replies short, and mention our business name."
    ),
    "language_preference": "Auto-detect",
    "automation_mode": "Safe",
}


def _is_ai_customized(settings: Optional[AISettings]) -> bool:
    """True once any AI setting differs from its seeded default.

    Testing the tone alone would miss a business that only wrote custom brand
    instructions, or changed automation mode / language preference - all of which are
    genuine customisation of the AI voice.
    """
    if settings is None:
        return False
    return any(
        getattr(settings, field, None) != default
        for field, default in _AI_SETTINGS_DEFAULTS.items()
    )


#: Older events are history, not activity.
RECENT_ACTIVITY = timedelta(days=30)
TREND_WEEKS = 6


def _handled_here(r: Review) -> bool:
    """Someone approved or wrote a reply in TickReply, or TickReply published one. A reply
    that was merely found on Google does not count."""
    return (
        r.user_action == "YES" or r.action_status in ("APPROVED", "EDITED") or r.google_posting_status == "POSTED"
    )


def _weekly_trend(reviews: List[Review], now: datetime, totals_available: bool) -> List[Dict[str, Any]]:
    """Reviews by the week in which customers wrote them (None if unavailable), and replies by
    the week in which TickReply published them. The last entry is the week that ends now."""
    received, replied = [0] * TREND_WEEKS, [0] * TREND_WEEKS

    def count(weeks: List[int], when: datetime) -> None:
        age = (now - when) // timedelta(weeks=1)
        if age < TREND_WEEKS:
            weeks[TREND_WEEKS - 1 - max(age, 0)] += 1

    for r in reviews:
        if totals_available:
            count(received, r.received_at)
        if r.published_by_us:
            count(replied, r.google_posting_attempted_at)
    return [
        {"week": f"W{i + 1}", "reviews": received[i] if totals_available else None, "replies": replied[i]}
        for i in range(TREND_WEEKS)
    ]


def _recent_activity(reviews: List[Review], location_names: Dict[int, str], now: datetime) -> List[Dict[str, str]]:
    """The latest events, dated by when they happened and not by when we stored them."""
    events = []
    for r in reviews:
        if r.published_by_us:
            # The only case in which TickReply itself published something.
            when, who, what, tone = r.google_posting_attempted_at, "You", f"posted reply for {r.reviewer_name}", "posted"
        else:
            when, who, what = r.received_at, r.reviewer_name, f"left a {r.rating}★ review"
            label = sentiment_label(r)
            tone = label.lower() if label in ("Positive", "Negative") else "review"
            if r.google_reply_state == "PENDING":
                what += " · Google is checking the reply"
            elif r.has_google_reply:
                what += " · has a reply on Google"
            elif _handled_here(r):
                what += " · reply approved, not published"
        if now - when <= RECENT_ACTIVITY:
            events.append((when, {
                "who": who,
                "what": what,
                "where": location_names.get(r.location_id, ""),
                "when": f"{when.day} {when:%b %Y}",
                "tone": tone,
            }))
    events.sort(key=lambda event: event[0], reverse=True)
    return [event for _, event in events[:8]]


@router.get("/overview")
async def get_analytics_overview(
    days: Optional[int] = Query(
        default=None, ge=0, le=3650, description="Filter metrics by last N days (7, 30, 90, 365); 0: all time"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # 1. Get user business
    result = await db.execute(
        select(Business).where(Business.user_id == current_user.id)
    )
    business = result.scalars().first()
    if not business:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No business found for this account",
        )

    # 2. Get all locations for business
    loc_result = await db.execute(
        select(Location).where(Location.business_id == business.id)
    )
    locations = loc_result.scalars().all()
    loc_ids = [l.id for l in locations]

    # Check settings for dynamic onboarding checklist
    ai_stmt = select(AISettings).where(AISettings.business_id == business.id)
    ai_res = await db.execute(ai_stmt)
    ai_settings = ai_res.scalar_one_or_none()

    wa_stmt = select(WhatsAppSettings).where(WhatsAppSettings.business_id == business.id)
    wa_res = await db.execute(wa_stmt)
    wa_settings = wa_res.scalar_one_or_none()

    connected_locations = [l for l in locations if l.status == LocationStatus.CONNECTED]

    # --- Onboarding flags: derived from persisted state only --------------------
    # A Location row is auto-created at signup, so "a location exists" is not proof of a
    # Google connection. `status` is only set to Connected by linking a Google profile.
    has_google_connection = len(connected_locations) > 0

    has_ai_customized = _is_ai_customized(ai_settings)

    # phone_number is pre-filled with the signup phone on account creation and again
    # by GET /settings/whatsapp, so its mere presence proves nothing. The only writer
    # that bumps `updated_at` is PUT /settings/whatsapp, so "the user actually saved an
    # alert phone in Settings" is: a real number, written after the row was created.
    has_whatsapp_phone = bool(
        wa_settings
        and (wa_settings.phone_number or "").strip()
        and wa_settings.updated_at > wa_settings.created_at
    )

    # 3. Get reviews
    now = datetime.now(timezone.utc)
    rev_result = await db.execute(select(Review).where(Review.location_id.in_(loc_ids)))
    all_reviews = rev_result.scalars().all()
    period = timedelta(days=days) if days and days > 0 else None

    def in_period(when: datetime) -> bool:
        return period is None or now - when <= period

    # By when customers wrote them: importing old reviews must not look like receiving them.
    reviews = [r for r in all_reviews if in_period(r.received_at)]

    # 4. Totals of reviews: unavailable while Google's answer about aggregation is pending.
    without_totals = await locations_without_totals(db, business.id)
    totals_available = not without_totals
    totals = review_totals(reviews, available=totals_available)
    rating_distribution = [
        {"rating": f"{stars}★", "count": sum(1 for r in reviews if r.rating == stars)} for stars in (5, 4, 3, 2, 1)
    ] if totals_available else None

    # 5. What was done in TickReply. An approval is not a publication, and a reply that was
    # found on Google is neither.
    replies_posted = sum(1 for r in all_reviews if r.published_by_us and in_period(r.google_posting_attempted_at))
    # When someone approved is not recorded, so there is no number for a period.
    replies_approved = None if period else sum(
        1 for r in all_reviews if r.action_status in ("APPROVED", "EDITED")
    )
    # Alerts that were delivered to Twilio and still wait for an answer.
    whatsapp_pending = await db.scalar(
        select(func.count())
        .select_from(WhatsAppReviewAlert)
        .join(Review, Review.id == WhatsAppReviewAlert.review_id)
        .where(
            WhatsAppReviewAlert.business_id == business.id,
            WhatsAppReviewAlert.alert_state.in_(OPEN_ALERT_STATES),
            WhatsAppReviewAlert.sent_at.is_not(None),
            # Or it was decided in the dashboard, which leaves the alert open.
            Review.action_status.in_(("WAITING", "EDITING")),
        )
    )

    # 6. Location performance
    locations_perf = []
    for l in locations:
        location_totals = review_totals(
            [r for r in reviews if r.location_id == l.id], available=l.id not in without_totals
        )
        locations_perf.append({
            "id": l.id,
            "name": f"{business.name} — {l.name}",
            "city": l.city,
            "totalReviews": location_totals["total_reviews"],
            "rating": location_totals["rating"],
            "pendingReplies": location_totals["pending_replies"],
            "negativeReviews": location_totals["negative_reviews"],
            "status": l.status,
        })

    # 7. Trend and activity. Both have periods of their own, whatever `days` is.
    reviews_trend = _weekly_trend(all_reviews, now, totals_available)
    recent_activity = _recent_activity(
        all_reviews, {l.id: f"{business.name} — {l.name}" for l in locations}, now
    )

    return {
        # None means unavailable, never zero. Without reviews there is no average rating either.
        "review_totals_available": totals_available,
        "total_reviews": totals["total_reviews"],
        "average_rating": totals["rating"],
        "pending_replies": totals["pending_replies"],
        "negative_reviews": totals["negative_reviews"],
        "replies_posted": replies_posted,
        "replies_approved": replies_approved,
        # Not recorded: whether a reply was approved by a person or by the Auto mode, when it was
        # approved, and which tone each reply really had (an edit keeps the tone of the draft).
        "auto_replies": None,
        "avg_response_time": None,
        "tone_usage": None,
        "whatsapp_pending": whatsapp_pending,
        "connected_locations": len(connected_locations),
        "total_locations": len(locations),
        "rating_distribution": rating_distribution,
        "reviews_trend": reviews_trend,
        "locations_performance": locations_perf,
        "recent_activity": recent_activity,
        "onboarding": {
            "connect_google": has_google_connection,
            "customize_ai": has_ai_customized,
            "setup_whatsapp": has_whatsapp_phone,
            # Action-based, never draft-based: an AI draft alone is not a reply.
            "first_reply": any(_handled_here(r) for r in all_reviews),
        },
    }

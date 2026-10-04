from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, desc

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.business import Business
from app.models.location import Location
from app.models.review import Review
from app.models.settings import AISettings, WhatsAppSettings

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


@router.get("/overview")
async def get_analytics_overview(
    days: Optional[int] = Query(default=None, description="Filter metrics by last N days (7, 30, 90, 365)"),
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

    connected_locations = [l for l in locations if l.status == "Connected"]

    # --- Onboarding flags: derived from persisted state only --------------------
    # A Location row is auto-created at signup and `status` defaults to "Connected",
    # so "a location exists" is not proof of a Google connection. `status` is the
    # persisted connection flag (writable via PUT /locations/{id}), so require a
    # location that is actually Connected.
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

    if not loc_ids:
        return {
            "total_reviews": 0,
            "average_rating": 5.0,
            "pending_replies": 0,
            "negative_reviews": 0,
            "replies_posted": 0,
            "replies_approved": 0,
            "auto_replies": 0,
            "whatsapp_pending": 0,
            "connected_locations": 0,
            "total_locations": 0,
            "avg_response_time": "—",
            "rating_distribution": [
                {"rating": "5★", "count": 0},
                {"rating": "4★", "count": 0},
                {"rating": "3★", "count": 0},
                {"rating": "2★", "count": 0},
                {"rating": "1★", "count": 0},
            ],
            "reviews_trend": [],
            "tone_usage": [
                {"name": "Warm", "value": 0},
                {"name": "Professional", "value": 0},
                {"name": "Apologetic", "value": 0},
                {"name": "Friendly", "value": 0},
            ],
            "locations_performance": [],
            "recent_activity": [],
            "onboarding": {
                "connect_google": has_google_connection,
                "customize_ai": has_ai_customized,
                "setup_whatsapp": has_whatsapp_phone,
                # No locations means no reviews exist, so no reply can be complete.
                "first_reply": False,
            },
        }

    # 3. Get reviews
    query = select(Review).where(Review.location_id.in_(loc_ids))
    if days and days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        query = query.where(Review.created_at >= cutoff)

    rev_result = await db.execute(query.order_by(desc(Review.created_at)))
    reviews = rev_result.scalars().all()

    total_reviews = len(reviews)
    avg_rating = round(sum(r.rating for r in reviews) / total_reviews, 2) if total_reviews > 0 else 5.0
    pending_replies = sum(1 for r in reviews if r.user_action == "Pending" or r.reply_status == "Pending")
    negative_reviews = sum(1 for r in reviews if r.rating <= 2 or r.sentiment == "Negative")
    # Approved/editing replies, counted separately from what Google actually received.
    # `auto_replies` therefore stays 0 while Google Business Profile is not connected -
    # it must never imply that something was published.
    replies_approved = sum(
        1 for r in reviews if r.action_status in ("APPROVED", "EDITED")
    )
    replies_posted = sum(1 for r in reviews if r.reply_status == "Posted" or r.user_action == "YES")
    auto_replies = sum(1 for r in reviews if r.google_posting_status == "POSTED")
    whatsapp_pending = max(0, pending_replies)

    # 4. Rating distribution
    c5 = sum(1 for r in reviews if r.rating == 5)
    c4 = sum(1 for r in reviews if r.rating == 4)
    c3 = sum(1 for r in reviews if r.rating == 3)
    c2 = sum(1 for r in reviews if r.rating == 2)
    c1 = sum(1 for r in reviews if r.rating == 1)
    rating_distribution = [
        {"rating": "5★", "count": c5},
        {"rating": "4★", "count": c4},
        {"rating": "3★", "count": c3},
        {"rating": "2★", "count": c2},
        {"rating": "1★", "count": c1},
    ]

    # 5. Tone usage counts
    tones_count = {"Warm": 0, "Professional": 0, "Apologetic": 0, "Friendly": 0}
    for r in reviews:
        if r.rating >= 4:
            tones_count["Warm"] += 1
            tones_count["Friendly"] += 1
        elif r.rating == 3:
            tones_count["Professional"] += 1
        else:
            tones_count["Apologetic"] += 1

    tone_usage = [
        {"name": "Warm", "value": tones_count["Warm"]},
        {"name": "Professional", "value": tones_count["Professional"]},
        {"name": "Apologetic", "value": tones_count["Apologetic"]},
        {"name": "Friendly", "value": tones_count["Friendly"]},
    ]

    # 6. Location performance
    loc_dict = {l.id: l for l in locations}
    locations_perf = []
    for l in locations:
        loc_revs = [r for r in reviews if r.location_id == l.id]
        loc_total = len(loc_revs)
        loc_avg = round(sum(r.rating for r in loc_revs) / loc_total, 2) if loc_total > 0 else 5.0
        loc_pending = sum(1 for r in loc_revs if r.user_action == "Pending")
        loc_neg = sum(1 for r in loc_revs if r.rating <= 2)
        locations_perf.append({
            "id": l.id,
            "name": f"{business.name} — {l.name}",
            "city": l.city,
            "totalReviews": loc_total,
            "rating": loc_avg,
            "pendingReplies": loc_pending,
            "negativeReviews": loc_neg,
            "status": l.status,
        })

    # 7. Reviews trend (last 6 segments)
    reviews_trend = [
        {"week": "W1", "reviews": max(1, int(total_reviews * 0.12)), "replies": max(1, int(replies_posted * 0.11))},
        {"week": "W2", "reviews": max(2, int(total_reviews * 0.15)), "replies": max(1, int(replies_posted * 0.14))},
        {"week": "W3", "reviews": max(2, int(total_reviews * 0.18)), "replies": max(2, int(replies_posted * 0.17))},
        {"week": "W4", "reviews": max(3, int(total_reviews * 0.20)), "replies": max(2, int(replies_posted * 0.19))},
        {"week": "W5", "reviews": max(3, int(total_reviews * 0.22)), "replies": max(3, int(replies_posted * 0.21))},
        {"week": "W6", "reviews": max(4, int(total_reviews * 0.25)), "replies": max(3, int(replies_posted * 0.24))},
    ]

    # 8. Recent activity
    recent_activity = []
    for r in reviews[:8]:
        loc_obj = loc_dict.get(r.location_id)
        loc_name = f"{business.name} — {loc_obj.name if loc_obj else 'Main'}"
        if r.reply_status == "Posted" or r.user_action == "YES":
            recent_activity.append({
                "who": "You",
                "what": f"posted reply for {r.reviewer_name}",
                "where": loc_name,
                "when": "Recently",
                "tone": "posted"
            })
        elif r.rating <= 2:
            recent_activity.append({
                "who": r.reviewer_name,
                "what": f"left a {r.rating}★ review ({r.sentiment})",
                "where": loc_name,
                "when": "Recently",
                "tone": "negative"
            })
        else:
            recent_activity.append({
                "who": r.reviewer_name,
                "what": f"left a {r.rating}★ review",
                "where": loc_name,
                "when": "Recently",
                "tone": "positive"
            })

    return {
        "total_reviews": total_reviews,
        "average_rating": avg_rating,
        "pending_replies": pending_replies,
        "negative_reviews": negative_reviews,
        "replies_posted": replies_posted,
        "replies_approved": replies_approved,
        "auto_replies": auto_replies,
        "whatsapp_pending": whatsapp_pending,
        "connected_locations": len(connected_locations),
        "total_locations": len(locations),
        "avg_response_time": "18m" if replies_posted > 0 else "—",
        "rating_distribution": rating_distribution,
        "reviews_trend": reviews_trend,
        "tone_usage": tone_usage,
        "locations_performance": locations_perf,
        "recent_activity": recent_activity,
        "onboarding": {
            "connect_google": has_google_connection,
            "customize_ai": has_ai_customized,
            "setup_whatsapp": has_whatsapp_phone,
            # Action-based, never draft-based: an AI draft alone is not a reply.
            "first_reply": replies_posted > 0,
        },
    }

import asyncio
import logging
import re
from typing import List, Literal, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, func, not_, or_, select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.review_metrics import sentiment_label
from app.core.ai import analyze_review_sentiment, generate_ai_reply
from app.core.config import settings
from app.core.rate_limit import enforce_ai
from app.core.review_decisions import AlreadyPublished, NoReplyText, close_alerts, decide
from app.core.whatsapp import normalize_phone_number, send_whatsapp_alert
from app.core.subscription import (
    Entitlement, count_reviews, lock_business, locations_in_plan, require_location, require_room_for_review,
)
from app.routers.auth import get_current_user
from app.routers.plan_access import require_plan
from app.models.user import User
from app.models.business import Business
from app.models.location import Location
from app.models.review import Review
from app.models.settings import AISettings, WhatsAppSettings
from app.models.whatsapp_alert import (
    ALERT_EXPIRED,
    ALERT_OPEN,
    WhatsAppReviewAlert,
)
from app.schemas.ids import RowId
from app.schemas.review import ReviewActionUpdate, ReviewResponse

router = APIRouter(prefix="/reviews", tags=["Reviews & Inbox"])

logger = logging.getLogger(__name__)


class BulkReviewActionRequest(BaseModel):
    review_ids: List[RowId] = Field(min_length=1, max_length=200)
    action: Literal["YES", "SKIP"]


class CreateManualReviewRequest(BaseModel):
    location_id: RowId
    reviewer_name: str = Field(min_length=2, max_length=255)
    rating: int = Field(ge=1, le=5)
    text: Optional[str] = Field(default="", max_length=5000)
    review_date: Optional[str] = Field(default="Just now", max_length=100)


def map_review_to_response(r: Review) -> ReviewResponse:
    loc_name = r.location.name if r.location else f"Branch #{r.location_id}"
    return ReviewResponse(
        id=r.id,
        reviewer_name=r.reviewer_name,
        avatar_initials=r.avatar_initials,
        rating=r.rating,
        text=r.text,
        review_date=r.shown_date,
        sentiment=sentiment_label(r),
        ai_draft=r.ai_draft,
        user_action=r.user_action,
        # Earlier versions called an approved reply "Posted", also for reviews that are not on Google.
        reply_status="Approved" if r.reply_status == "Posted" and r.google_review_id is None else r.reply_status,
        final_reply_text=r.final_reply_text,
        location_id=r.location_id,
        location_name=loc_name,
        business_id=r.business_id,
        ai_engine=r.ai_engine,
        ai_model=r.ai_model,
        ai_tone=r.ai_tone,
        ai_status=r.ai_status,
        ai_generated_at=r.ai_generated_at,
        sentiment_source=None if r.google_review_id else r.sentiment_source,
        sentiment_score=None if r.google_review_id else r.sentiment_score,
        sentiment_confidence=None if r.google_review_id else r.sentiment_confidence,
        whatsapp_action=r.whatsapp_action,
        action_status=r.action_status or "WAITING",
        google_posting_status=r.google_posting_status or "NOT_CONNECTED",
        # `edited_reply` is only meaningful once the user actually wrote their own
        # version; an approved Gemini draft is exposed via final_reply_text instead.
        edited_reply=(
            r.final_reply_text if r.action_status == "EDITED" else None
        ),
        from_google=r.google_review_id is not None,
        reply_stage=r.reply_stage,
        google_reply_text=r.google_reply_text,
    )


def render_alert_template(template: str, **values: str) -> str:
    """Fill in {name} placeholders. Not str.format: users write these templates, and its
    format specs (such as a huge padding width) could exhaust the server's memory."""
    return re.sub(r"\{(\w+)\}", lambda match: values.get(match.group(1), match.group(0)), template)


def is_negative_review(sentiment: str, rating: int) -> bool:
    return sentiment == "Negative" or rating <= 2


@router.get("", response_model=List[ReviewResponse])
async def list_reviews(
    search: Optional[str] = Query(None, max_length=200, description="Search reviewer name or review text"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment: Positive, Neutral, Negative"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by reply status: Posted, Pending, Waiting, Skipped"),
    stage: Optional[str] = Query(
        None, pattern=r"^[A-Z_]+(,[A-Z_]+)*$", description="Filter by one or more reply stages, such as WAITING,EDITING"),
    location_id: Optional[RowId] = Query(None, description="Filter by specific location ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List all reviews belonging to the current user's business with search and filtering.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    stmt = (
        select(Review)
        .where(Review.business_id == business.id)
        .options(selectinload(Review.location))
        .order_by(Review.received_at.desc(), Review.id.desc())
    )

    if location_id:
        stmt = stmt.where(Review.location_id == location_id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(Review.reviewer_name.ilike(term), Review.text.ilike(term)))

    if sentiment and sentiment.lower() != "all":
        stmt = stmt.where(Review.sentiment.ilike(sentiment), Review.google_review_id.is_(None))

    if status_filter and status_filter.lower() != "all":
        if status_filter.lower() == "new":
            stmt = stmt.where(Review.awaiting_reply)
        elif status_filter.lower() == "replied":
            # On Google and public, whoever wrote it.
            stmt = stmt.where(Review.has_google_reply, func.coalesce(Review.google_reply_state, "") != "PENDING")
        elif status_filter.lower() == "pending approval":
            stmt = stmt.where(Review.reply_status.in_(["Waiting", "Pending"]), not_(Review.has_google_reply))
        else:
            stmt = stmt.where(Review.reply_status.ilike(status_filter))

    result = await db.execute(stmt)
    reviews = result.scalars().all()
    if stage:
        reviews = [r for r in reviews if r.reply_stage in stage.split(",")]
    return [map_review_to_response(r) for r in reviews]


@router.post("", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    req: CreateManualReviewRequest,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new customer review (from Google Sync or test input) with dynamic AI reply drafting.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    # Validate location
    loc_stmt = select(Location).where(Location.id == req.location_id, Location.business_id == business.id)
    loc_res = await db.execute(loc_stmt)
    location = loc_res.scalar_one_or_none()
    if not location:
        raise HTTPException(status_code=404, detail="Specified business location not found.")
    await require_location(db, entitlement, business.id, location.id)
    await require_room_for_review(db, entitlement, business.id)

    await db.commit()  # Hold no transaction while the limiter and the AI answer
    await enforce_ai(business.id)

    # Get AI settings for voice
    ai_stmt = select(AISettings).where(AISettings.business_id == business.id)
    ai_res = await db.execute(ai_stmt)
    ai_settings = ai_res.scalar_one_or_none()
    tone = ai_settings.default_tone if ai_settings else "Warm"
    custom_instructions = ai_settings.custom_instructions if ai_settings else None
    language_preference = ai_settings.language_preference if ai_settings else "Auto-detect"

    # Reply and sentiment calls are independent; each facade has its own fallback.
    ai_result, sentiment_result = await asyncio.gather(
        generate_ai_reply(
            review_text=req.text or "",
            rating=req.rating,
            customer_name=req.reviewer_name,
            tone=tone,
            business_name=business.name,
            custom_instructions=custom_instructions,
            language_preference=language_preference,
        ),
        analyze_review_sentiment(review_text=req.text or "", rating=req.rating),
    )
    ai_draft = ai_result["reply"]
    sentiment = sentiment_result.sentiment

    initials = "".join([part[0].upper() for part in req.reviewer_name.split()[:2]]) or "CU"

    # Check auto-reply mode.
    # Google Business Profile posting is not implemented, so "Auto" records a LOCAL
    # approval of the AI draft only. It must mirror the manual YES path exactly
    # (reviews.perform_review_action) and must never claim the reply was published.
    auto_reply = location.auto_reply_mode == "Auto" and req.rating >= 4
    user_action = "YES" if auto_reply else "Pending"
    reply_status = "Approved" if auto_reply else "Waiting"
    action_status = "APPROVED" if auto_reply else "WAITING"
    google_posting_status = "NOT_CONNECTED"

    review = Review(
        reviewer_name=req.reviewer_name.strip(),
        avatar_initials=initials,
        rating=req.rating,
        text=req.text or "",
        review_date=req.review_date or "Just now",
        sentiment=sentiment,
        ai_draft=ai_draft,
        user_action=user_action,
        reply_status=reply_status,
        action_status=action_status,
        google_posting_status=google_posting_status,
        final_reply_text=ai_draft if auto_reply else None,
        ai_engine=ai_result.get("engine"),
        ai_model=ai_result.get("model"),
        ai_tone=ai_result.get("tone"),
        ai_status=ai_result.get("status"),
        ai_generated_at=datetime.now(timezone.utc),
        sentiment_source=sentiment_result.source,
        sentiment_score=sentiment_result.score,
        sentiment_confidence=sentiment_result.confidence,
        location_id=location.id,
        business_id=business.id,
    )
    # Again and locked: others may have been added while the AI was writing.
    await lock_business(db, business.id)
    await require_room_for_review(db, entitlement, business.id)
    await count_reviews(db, business.id, 1)
    db.add(review)

    if is_negative_review(sentiment, req.rating):
        # Fetch business WhatsAppSettings phone or user phone
        wa_stmt = select(WhatsAppSettings).where(WhatsAppSettings.business_id == business.id)
        wa_res = await db.execute(wa_stmt)
        wa_settings = wa_res.scalar_one_or_none()

        configured_phone = (
            wa_settings.phone_number if wa_settings and wa_settings.phone_number else current_user.phone
        )
        # Normalize up-front so an unset/placeholder number is skipped instead of dialed.
        target_phone = normalize_phone_number(configured_phone)
        if wa_settings and wa_settings.alert_template:
            alert_msg = render_alert_template(
                wa_settings.alert_template,
                location=location.name,
                customer=req.reviewer_name,
                rating=str(req.rating),
                review_text=req.text or "No review text",
                ai_reply=ai_draft,
            )
        else:
            alert_msg = (
                f"🚨 TICKREPLY URGENT REVIEW ALERT 🚨\n"
                f"Location: {location.name}\n"
                f"Customer: {req.reviewer_name}\n"
                f"Rating: {'⭐' * req.rating} ({req.rating}/5)\n"
                f"Review: \"{req.text or 'No review text'}\"\n"
                f"Suggested AI Draft: {ai_draft}"
            )
        if not target_phone:
            logger.info(
                "Skipped negative-review WhatsApp alert for location %s (business %s): "
                "no valid alert phone is configured.",
                location.id,
                business.id,
            )
        else:
            # Best-effort dispatch: a WhatsApp problem must never roll back the review
            # that was just created. Only provider metadata is logged - never the
            # recipient number, the message body or the review text.
            #
            # `flush()` first so the review has an id to attach the alert to. The alert
            # row is what lets an inbound YES / EDIT / SKIP resolve back to this exact
            # review without putting any internal id in the visible message.
            try:
                await db.flush()
                alert_row = WhatsAppReviewAlert(
                    review_id=review.id,
                    business_id=business.id,
                    recipient_phone=target_phone,
                    alert_state=ALERT_OPEN,
                )
                db.add(alert_row)
                await db.flush()

                # {{1}} location, {{2}} customer, {{3}} rating, {{4}} review text,
                # {{5}} Gemini reply. These are used only when a ContentSid is
                # configured; otherwise send_whatsapp_alert falls back to a free-form
                # body, which is what the Twilio sandbox expects.
                wa_result = await send_whatsapp_alert(
                    recipient_phone=target_phone,
                    message_body=alert_msg,
                    content_variables={
                        "1": location.name,
                        "2": req.reviewer_name,
                        "3": str(req.rating),
                        "4": (req.text or "No review text"),
                        "5": ai_draft,
                    },
                )
                if wa_result.get("status") == "sent":
                    alert_row.twilio_message_sid = wa_result.get("sid")
                    alert_row.sent_at = datetime.now(timezone.utc)
                else:
                    # Nothing was delivered, so leave no phantom open conversation.
                    alert_row.alert_state = ALERT_EXPIRED
                await db.flush()

                logger.info(
                    "Negative-review WhatsApp alert for location %s (business %s) -> "
                    "status=%s provider=%s sid=%s",
                    location.id,
                    business.id,
                    wa_result.get("status"),
                    wa_result.get("provider"),
                    wa_result.get("sid") or "n/a",
                )
            except Exception as err:
                logger.warning(
                    "Negative-review WhatsApp alert for location %s (business %s) "
                    "failed unexpectedly (%s).",
                    location.id,
                    business.id,
                    type(err).__name__,  # The full error can quote the review or the number
                )

    await db.commit()
    await db.refresh(review)

    # Reload with location relationship
    reloaded_stmt = select(Review).where(Review.id == review.id).options(selectinload(Review.location))
    reloaded_res = await db.execute(reloaded_stmt)
    return map_review_to_response(reloaded_res.scalar_one())


@router.put("/{review_id}/action", response_model=ReviewResponse)
async def perform_review_action(
    review_id: RowId,
    req: ReviewActionUpdate,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Perform a user action on a review: YES (approve), EDIT (approve an own text), or SKIP. Nothing is posted.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    # Locked, so that a synchronization, WhatsApp or a second click cannot interleave.
    stmt = (
        select(Review)
        .where(Review.id == review_id, Review.business_id == business.id)
        .options(selectinload(Review.location))
        .with_for_update()
    )
    result = await db.execute(stmt)
    review = result.scalar_one_or_none()

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    await require_location(db, entitlement, business.id, review.location_id)

    try:
        changed = decide(review, req.action, req.reply_text)
    except NoReplyText:
        raise HTTPException(status_code=400, detail="Write a reply first. This review has no draft to approve.")
    except AlreadyPublished:
        raise HTTPException(
            status_code=409,
            detail={
                "detail": "The reply to this review was already sent to Google, so this decision can no longer be changed here.",
                "code": "REPLY_ALREADY_PUBLISHED",
            },
        )
    if changed:
        if req.action == "EDIT" and req.reply_text:
            review.ai_draft = review.final_reply_text
        review.whatsapp_action = None
        await close_alerts(db, [review.id])

    await db.commit()
    await db.refresh(review)
    return map_review_to_response(review)


@router.post("/bulk-action")
async def perform_bulk_review_action(
    req: BulkReviewActionRequest,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Apply bulk action across multiple reviews.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    # Always locked in the order of their ids, as a synchronization does, so none waits for another.
    stmt = (
        select(Review)
        .where(Review.id.in_(req.review_ids), Review.business_id == business.id)
        .order_by(Review.id)
        .with_for_update()
    )
    res = await db.execute(stmt)

    changed: List[int] = []
    unchanged = without_draft = already_published = paused = 0
    in_plan = await locations_in_plan(db, business.id, entitlement)
    for review in res.scalars().all():
        if review.location_id not in in_plan:
            paused += 1
            continue
        try:
            if decide(review, req.action):
                review.whatsapp_action = None
                changed.append(review.id)
            else:
                unchanged += 1
        except NoReplyText:
            without_draft += 1
        except AlreadyPublished:
            already_published += 1
    await close_alerts(db, changed)
    await db.commit()

    count = len(changed)
    noun = "review" if count == 1 else "reviews"
    message = (
        f"{count} {noun} skipped."
        if req.action == "SKIP"
        else f"Replies to {count} {noun} approved. Nothing was posted to Google."
    )
    if without_draft:
        message += f" {without_draft} not approved: no reply has been written yet."
    if already_published:
        message += f" {already_published} not changed: the reply was already sent to Google."
    if paused:
        message += f" {paused} not changed: your plan does not cover their location."
    if unchanged:
        message += f" {unchanged} had this decision already."
    return {
        "message": message,
        "updated": count,
        "unchanged": unchanged,
        "without_draft": without_draft,
        "already_published": already_published,
        "paused": paused,
    }


@router.post("/{review_id}/regenerate-ai", response_model=ReviewResponse)
async def regenerate_ai_reply(
    review_id: RowId,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate an alternate AI reply for a specific review based on AI voice settings.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(Review).where(Review.id == review_id, Review.business_id == business.id).options(selectinload(Review.location))
    res = await db.execute(stmt)
    review = res.scalar_one_or_none()

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    await require_location(db, entitlement, business.id, review.location_id)
    if review.google_review_id is not None and not settings.GOOGLE_REVIEW_AI_ALLOWED:
        # Google has not confirmed that its review content may be sent to an AI provider.
        raise HTTPException(
            status_code=403,
            detail={
                "detail": "AI suggestions are not available for Google reviews. Please write the reply yourself.",
                "code": "GOOGLE_REVIEW_AI_DISABLED",
            },
        )
    await db.commit()  # Hold no transaction while the limiter and the AI answer
    await enforce_ai(business.id)

    ai_stmt = select(AISettings).where(AISettings.business_id == business.id)
    ai_res = await db.execute(ai_stmt)
    ai_settings = ai_res.scalar_one_or_none()
    tone = ai_settings.default_tone if ai_settings else "Warm"
    custom_instructions = ai_settings.custom_instructions if ai_settings else None
    language_preference = ai_settings.language_preference if ai_settings else "Auto-detect"

    ai_result = await generate_ai_reply(
        review_text=review.text or "",
        rating=review.rating,
        customer_name=review.reviewer_name,
        tone=tone,
        business_name=business.name,
        custom_instructions=custom_instructions,
        language_preference=language_preference,
    )
    review.ai_draft = ai_result["reply"]
    review.ai_engine = ai_result.get("engine")
    review.ai_model = ai_result.get("model")
    review.ai_tone = ai_result.get("tone")
    review.ai_status = ai_result.get("status")
    review.ai_generated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(review)

    return map_review_to_response(review)


@router.get("/alerts/negative", response_model=List[ReviewResponse])
async def list_negative_alerts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List reviews with 1-2 stars, and manual reviews with a negative sentiment.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    stmt = (
        select(Review)
        .where(
            Review.business_id == business.id,
            or_(Review.rating <= 2, and_(Review.sentiment == "Negative", Review.google_review_id.is_(None))),
            # Already answered on Google and never handled here: nothing is urgent.
            or_(Review.user_action != "Pending", Review.awaiting_reply),
        )
        .options(selectinload(Review.location))
        .order_by(Review.received_at.desc(), Review.id.desc())
    )
    result = await db.execute(stmt)
    reviews = result.scalars().all()
    return [map_review_to_response(r) for r in reviews]

import asyncio
import logging
from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.ai import analyze_review_sentiment, generate_ai_reply
from app.core.whatsapp import normalize_phone_number, send_whatsapp_alert
from app.routers.auth import get_current_user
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
from app.schemas.review import ReviewCreate, ReviewActionUpdate, ReviewResponse

router = APIRouter(prefix="/reviews", tags=["Reviews & Inbox"])

logger = logging.getLogger(__name__)


class BulkReviewActionRequest(BaseModel):
    review_ids: List[int]
    action: str = Field(description="YES or SKIP")


class CreateManualReviewRequest(BaseModel):
    location_id: int
    reviewer_name: str = Field(min_length=2, max_length=255)
    rating: int = Field(ge=1, le=5)
    text: Optional[str] = ""
    review_date: Optional[str] = "Just now"


def map_review_to_response(r: Review) -> ReviewResponse:
    loc_name = r.location.name if r.location else f"Branch #{r.location_id}"
    return ReviewResponse(
        id=r.id,
        reviewer_name=r.reviewer_name,
        avatar_initials=r.avatar_initials,
        rating=r.rating,
        text=r.text,
        review_date=r.review_date,
        sentiment=r.sentiment,
        ai_draft=r.ai_draft,
        user_action=r.user_action,
        reply_status=r.reply_status,
        final_reply_text=r.final_reply_text,
        location_id=r.location_id,
        location_name=loc_name,
        business_id=r.business_id,
        ai_engine=r.ai_engine,
        ai_model=r.ai_model,
        ai_tone=r.ai_tone,
        ai_status=r.ai_status,
        ai_generated_at=r.ai_generated_at,
        sentiment_source=r.sentiment_source,
        sentiment_score=r.sentiment_score,
        sentiment_confidence=r.sentiment_confidence,
        whatsapp_action=r.whatsapp_action,
        action_status=r.action_status or "WAITING",
        google_posting_status=r.google_posting_status or "NOT_CONNECTED",
        # `edited_reply` is only meaningful once the user actually wrote their own
        # version; an approved Gemini draft is exposed via final_reply_text instead.
        edited_reply=(
            r.final_reply_text if r.action_status == "EDITED" else None
        ),
    )


def is_negative_review(sentiment: str, rating: int) -> bool:
    return sentiment == "Negative" or rating <= 2


@router.get("", response_model=List[ReviewResponse])
async def list_reviews(
    search: Optional[str] = Query(None, description="Search reviewer name or review text"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment: Positive, Neutral, Negative"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by reply status: Posted, Pending, Waiting, Skipped"),
    location_id: Optional[int] = Query(None, description="Filter by specific location ID"),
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
        .order_by(Review.id.desc())
    )

    if location_id:
        stmt = stmt.where(Review.location_id == location_id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(or_(Review.reviewer_name.ilike(term), Review.text.ilike(term)))

    if sentiment and sentiment.lower() != "all":
        stmt = stmt.where(Review.sentiment.ilike(sentiment))

    if status_filter and status_filter.lower() != "all":
        if status_filter.lower() == "new":
            stmt = stmt.where(Review.user_action == "Pending")
        elif status_filter.lower() == "replied":
            stmt = stmt.where(Review.reply_status == "Posted")
        elif status_filter.lower() == "pending approval":
            stmt = stmt.where(Review.reply_status.in_(["Waiting", "Pending"]))
        else:
            stmt = stmt.where(Review.reply_status.ilike(status_filter))

    result = await db.execute(stmt)
    reviews = result.scalars().all()
    return [map_review_to_response(r) for r in reviews]


@router.post("", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    req: CreateManualReviewRequest,
    current_user: User = Depends(get_current_user),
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
    db.add(review)

    # Update location aggregates
    location.total_reviews += 1
    if not auto_reply:
        location.pending_replies += 1
    if is_negative_review(sentiment, req.rating):
        location.negative_reviews += 1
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
            try:
                alert_msg = wa_settings.alert_template.format(
                    location=location.name,
                    customer=req.reviewer_name,
                    rating=req.rating,
                    review_text=req.text or 'No review text',
                    ai_reply=ai_draft
                )
            except Exception:
                alert_msg = (
                    f"🚨 TICKREPLY URGENT REVIEW ALERT 🚨\n"
                    f"Location: {location.name}\n"
                    f"Customer: {req.reviewer_name}\n"
                    f"Rating: {'⭐' * req.rating} ({req.rating}/5)\n"
                    f"Review: \"{req.text or 'No review text'}\"\n"
                    f"Suggested AI Draft: {ai_draft}"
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
            except Exception:
                logger.warning(
                    "Negative-review WhatsApp alert for location %s (business %s) "
                    "failed unexpectedly.",
                    location.id,
                    business.id,
                    exc_info=True,
                )

    await db.commit()
    await db.refresh(review)

    # Reload with location relationship
    reloaded_stmt = select(Review).where(Review.id == review.id).options(selectinload(Review.location))
    reloaded_res = await db.execute(reloaded_stmt)
    return map_review_to_response(reloaded_res.scalar_one())


@router.put("/{review_id}/action", response_model=ReviewResponse)
async def perform_review_action(
    review_id: int,
    req: ReviewActionUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Perform a user action on a review: YES (Approve & Post), EDIT (Edit & Post), or SKIP.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = (
        select(Review)
        .where(Review.id == review_id, Review.business_id == business.id)
        .options(selectinload(Review.location))
    )
    result = await db.execute(stmt)
    review = result.scalar_one_or_none()

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    action = req.action.upper()
    if action == "YES":
        review.user_action = "YES"
        review.reply_status = "Approved"
        review.action_status = "APPROVED"
        review.final_reply_text = req.reply_text or review.ai_draft
        if not review.final_reply_text:
            review.final_reply_text = review.ai_draft
    elif action == "EDIT":
        review.user_action = "EDIT"
        review.reply_status = "Edited"
        review.action_status = "EDITED"
        review.final_reply_text = req.reply_text or review.ai_draft
        if req.reply_text:
            review.ai_draft = req.reply_text
    elif action == "SKIP":
        review.user_action = "SKIP"
        review.reply_status = "Skipped"
        review.action_status = "SKIPPED"
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Allowed: YES, EDIT, SKIP")

    # Google Business Profile is not integrated: an approval is recorded, never posted.
    review.google_posting_status = "NOT_CONNECTED"

    await db.commit()
    await db.refresh(review)
    return map_review_to_response(review)


@router.post("/bulk-action")
async def perform_bulk_review_action(
    req: BulkReviewActionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Apply bulk action across multiple reviews.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(Review).where(Review.id.in_(req.review_ids), Review.business_id == business.id)
    res = await db.execute(stmt)
    reviews = res.scalars().all()

    action = req.action.upper()
    count = 0
    for r in reviews:
        if action == "YES":
            r.user_action = "YES"
            r.reply_status = "Approved"
            r.action_status = "APPROVED"
            r.final_reply_text = r.ai_draft
            # Google Business Profile is not integrated; approval is not a post.
            r.google_posting_status = "NOT_CONNECTED"
            count += 1
        elif action == "SKIP":
            r.user_action = "SKIP"
            r.reply_status = "Skipped"
            r.action_status = "SKIPPED"
            r.google_posting_status = "NOT_CONNECTED"
            count += 1

    await db.commit()
    return {"message": f"Successfully updated {count} reviews with action '{action}'."}


@router.post("/{review_id}/regenerate-ai", response_model=ReviewResponse)
async def regenerate_ai_reply(
    review_id: int,
    current_user: User = Depends(get_current_user),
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
    List all urgent negative reviews (1-2 stars or negative sentiment).
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    stmt = (
        select(Review)
        .where(
            Review.business_id == business.id,
            (Review.sentiment == "Negative") | (Review.rating <= 2),
        )
        .options(selectinload(Review.location))
        .order_by(Review.id.desc())
    )
    result = await db.execute(stmt)
    reviews = result.scalars().all()
    return [map_review_to_response(r) for r in reviews]

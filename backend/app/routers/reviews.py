from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.business import Business
from app.models.location import Location
from app.models.review import Review
from app.models.settings import AISettings
from app.schemas.review import ReviewCreate, ReviewActionUpdate, ReviewResponse

router = APIRouter(prefix="/reviews", tags=["Reviews & Inbox"])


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
    )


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

    # Calculate sentiment
    if req.rating >= 4:
        sentiment = "Positive"
    elif req.rating == 3:
        sentiment = "Neutral"
    else:
        sentiment = "Negative"

    # Get AI settings for voice
    ai_stmt = select(AISettings).where(AISettings.business_id == business.id)
    ai_res = await db.execute(ai_stmt)
    ai_settings = ai_res.scalar_one_or_none()
    tone = (ai_settings.default_tone if ai_settings else "Warm").lower()

    # Generate dynamic initial AI draft
    biz_name = business.name
    if req.rating <= 2:
        ai_draft = f"Dear {req.reviewer_name}, thank you for your feedback. We sincerely apologize that your experience did not meet expectations at {biz_name}. Our management is actively reviewing this."
    elif "casual" in tone:
        ai_draft = f"Thanks a lot for the review, {req.reviewer_name}! 😊 We loved having you at {biz_name}. See you again soon!"
    elif "formal" in tone or "professional" in tone:
        ai_draft = f"Thank you for your review, {req.reviewer_name}. The {biz_name} team appreciates your patronage and looks forward to your next visit."
    else:
        ai_draft = f"Hi {req.reviewer_name}, thank you so much for your review! We are delighted you enjoyed your time with us at {biz_name}."

    initials = "".join([part[0].upper() for part in req.reviewer_name.split()[:2]]) or "CU"

    # Check auto-reply mode
    auto_reply = location.auto_reply_mode == "Auto" and req.rating >= 4
    user_action = "YES" if auto_reply else "Pending"
    reply_status = "Posted" if auto_reply else "Waiting"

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
        final_reply_text=ai_draft if auto_reply else None,
        location_id=location.id,
        business_id=business.id,
    )
    db.add(review)

    # Update location aggregates
    location.total_reviews += 1
    if not auto_reply:
        location.pending_replies += 1
    if req.rating <= 2:
        location.negative_reviews += 1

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
        review.reply_status = "Posted"
        review.final_reply_text = req.reply_text or review.ai_draft
    elif action == "EDIT":
        review.user_action = "EDIT"
        review.reply_status = "Posted"
        review.final_reply_text = req.reply_text or review.ai_draft
        if req.reply_text:
            review.ai_draft = req.reply_text
    elif action == "SKIP":
        review.user_action = "SKIP"
        review.reply_status = "Skipped"
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Allowed: YES, EDIT, SKIP")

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
            r.reply_status = "Posted"
            r.final_reply_text = r.ai_draft
            count += 1
        elif action == "SKIP":
            r.user_action = "SKIP"
            r.reply_status = "Skipped"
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
    tone = (ai_settings.default_tone if ai_settings else "Warm").lower()
    biz_name = business.name

    if review.rating <= 2:
        new_draft = f"Dear {review.reviewer_name}, thank you for your feedback. We regret that we did not meet our high standards during your visit to {biz_name}. Our management team is reviewing this with our staff."
    elif tone == "casual":
        new_draft = f"Thanks so much for the stellar review, {review.reviewer_name}! 🌟 The entire {biz_name} crew loved having you over. See you again super soon!"
    elif tone == "formal" or tone == "professional":
        new_draft = f"We express our gratitude to {review.reviewer_name} for sharing your valued experience at {biz_name}. We remain committed to your complete satisfaction."
    else:
        new_draft = f"Thank you so much, {review.reviewer_name}! We are thrilled you had such a great time with us at {biz_name}. We look forward to seeing you again!"

    review.ai_draft = new_draft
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

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.business import Business
from app.models.location import Location
from app.models.review import Review
from app.schemas.review import ReviewCreate, ReviewActionUpdate, ReviewResponse

router = APIRouter(prefix="/reviews", tags=["Reviews & Inbox"])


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
        owner_action=r.owner_action,
        reply_status=r.reply_status,
        final_reply_text=r.final_reply_text,
        location_id=r.location_id,
        location_name=loc_name,
        business_id=r.business_id,
    )


async def seed_initial_reviews(business_id: int, location_id: int, location_name: str, db: AsyncSession):
    samples = [
        {
            "reviewer_name": "Eleanor Vance",
            "avatar_initials": "EV",
            "rating": 5,
            "text": "The attention to detail during my visit was exceptional. The staff anticipated my needs before I even voiced them.",
            "review_date": "2h ago",
            "sentiment": "Positive",
            "ai_draft": "Dear Eleanor, we are delighted to hear our team made your visit memorable. Anticipating our guests' needs is at the heart of our service philosophy.",
            "owner_action": "Pending",
            "reply_status": "Waiting",
        },
        {
            "reviewer_name": "Marcus Theron",
            "avatar_initials": "MT",
            "rating": 4,
            "text": "Fast service and the team really understood our complex requirements. Will be returning.",
            "review_date": "5h ago",
            "sentiment": "Positive",
            "ai_draft": "Hi Marcus, thank you for the feedback. We're thrilled our team handled things with the speed you expected.",
            "owner_action": "YES",
            "reply_status": "Posted",
        },
        {
            "reviewer_name": "Anita Desai",
            "avatar_initials": "AD",
            "rating": 1,
            "text": "Very bad service, had to wait 1 hour for my appointment. Staff was rude and unprofessional.",
            "review_date": "1d ago",
            "sentiment": "Negative",
            "ai_draft": "Hi Anita, we're truly sorry for the experience you had. This is not the standard we hold ourselves to. Our manager will reach out personally to make this right.",
            "owner_action": "Pending",
            "reply_status": "Pending",
        },
        {
            "reviewer_name": "Julian Thorne",
            "avatar_initials": "JT",
            "rating": 4,
            "text": "The atmosphere was refined, though wait time for the main course was longer than anticipated.",
            "review_date": "2d ago",
            "sentiment": "Neutral",
            "ai_draft": "Dear Julian, thank you for your kind words and honest feedback. We are working on streamlining our service flow.",
            "owner_action": "EDIT",
            "reply_status": "Posted",
        },
        {
            "reviewer_name": "Priya Menon",
            "avatar_initials": "PM",
            "rating": 5,
            "text": "Best experience! Highly recommend to everyone in the area.",
            "review_date": "3d ago",
            "sentiment": "Positive",
            "ai_draft": "Thank you so much, Priya! We're grateful for your kind words and 5-star review.",
            "owner_action": "YES",
            "reply_status": "Posted",
        },
        {
            "reviewer_name": "Rahul Shah",
            "avatar_initials": "RS",
            "rating": 2,
            "text": "Service was not attentive. Expected much better for the price point.",
            "review_date": "3d ago",
            "sentiment": "Negative",
            "ai_draft": "Hi Rahul, we apologize for falling short of your expectations. Our manager would like to make this right — please expect a follow up.",
            "owner_action": "Pending",
            "reply_status": "Waiting",
        },
        {
            "reviewer_name": "Sara Iyer",
            "avatar_initials": "SI",
            "rating": 5,
            "text": "",
            "review_date": "4d ago",
            "sentiment": "Positive",
            "ai_draft": "Thank you for the 5-star rating, Sara! We appreciate your support.",
            "owner_action": "YES",
            "reply_status": "Posted",
        },
        {
            "reviewer_name": "Devansh Kapoor",
            "avatar_initials": "DK",
            "rating": 3,
            "text": "Decent place. Could be better with service speed.",
            "review_date": "5d ago",
            "sentiment": "Neutral",
            "ai_draft": "Thanks for the feedback, Devansh. We'd love to know how we can improve for your next visit.",
            "owner_action": "SKIP",
            "reply_status": "Skipped",
        },
    ]

    for s in samples:
        rev = Review(
            reviewer_name=s["reviewer_name"],
            avatar_initials=s["avatar_initials"],
            rating=s["rating"],
            text=s["text"],
            review_date=s["review_date"],
            sentiment=s["sentiment"],
            ai_draft=s["ai_draft"],
            owner_action=s["owner_action"],
            reply_status=s["reply_status"],
            location_id=location_id,
            business_id=business_id,
        )
        db.add(rev)
    await db.commit()


@router.get("", response_model=List[ReviewResponse])
async def list_reviews(
    sentiment: Optional[str] = Query(None, description="Filter by sentiment: Positive, Neutral, Negative"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by reply status: Posted, Pending, Waiting, Skipped"),
    location_id: Optional[int] = Query(None, description="Filter by specific location ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    List all reviews belonging to the current user's business with filtering.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return []

    # Check if reviews exist; if 0, auto-seed
    count_stmt = select(Review).where(Review.business_id == business.id)
    count_res = await db.execute(count_stmt)
    existing_reviews = count_res.scalars().all()

    if not existing_reviews:
        # Get first location
        loc_stmt = select(Location).where(Location.business_id == business.id)
        loc_res = await db.execute(loc_stmt)
        location = loc_res.scalars().first()
        if not location:
            # Create default location
            location = Location(
                name=f"{business.name} — Main Branch",
                address="12 FC Road",
                city="Pune",
                business_id=business.id,
            )
            db.add(location)
            await db.commit()
            await db.refresh(location)

        await seed_initial_reviews(business.id, location.id, location.name, db)

    # Build query
    stmt = (
        select(Review)
        .where(Review.business_id == business.id)
        .options(selectinload(Review.location))
        .order_by(Review.id.asc())
    )

    if location_id:
        stmt = stmt.where(Review.location_id == location_id)

    if sentiment and sentiment.lower() != "all":
        stmt = stmt.where(Review.sentiment.ilike(sentiment))

    if status_filter and status_filter.lower() != "all":
        if status_filter.lower() == "new":
            stmt = stmt.where(Review.owner_action == "Pending")
        elif status_filter.lower() == "replied":
            stmt = stmt.where(Review.reply_status == "Posted")
        elif status_filter.lower() == "pending approval":
            stmt = stmt.where(Review.reply_status.in_(["Waiting", "Pending"]))
        else:
            stmt = stmt.where(Review.reply_status.ilike(status_filter))

    result = await db.execute(stmt)
    reviews = result.scalars().all()
    return [map_review_to_response(r) for r in reviews]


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
        review.owner_action = "YES"
        review.reply_status = "Posted"
        review.final_reply_text = req.reply_text or review.ai_draft
    elif action == "EDIT":
        review.owner_action = "EDIT"
        review.reply_status = "Posted"
        review.final_reply_text = req.reply_text or review.ai_draft
        if req.reply_text:
            review.ai_draft = req.reply_text
    elif action == "SKIP":
        review.owner_action = "SKIP"
        review.reply_status = "Skipped"
    else:
        raise HTTPException(status_code=400, detail="Invalid action. Allowed: YES, EDIT, SKIP")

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
        .order_by(Review.id.asc())
    )
    result = await db.execute(stmt)
    reviews = result.scalars().all()
    return [map_review_to_response(r) for r in reviews]

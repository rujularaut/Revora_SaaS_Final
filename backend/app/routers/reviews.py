import asyncio
import logging
from typing import Any, Dict, List, Literal, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import and_, func, not_, or_, select

from app.core import ai_lease, manual_reviews, whatsapp_outbox
from app.core.database import get_db
from app.core.exceptions import coded_error
from app.core.review_metrics import sentiment_label
from app.core.ai import analyze_review_sentiment, generate_ai_reply
from app.core.gemini_client import sentiment_from_rating
from app.core.config import settings
from app.core.rate_limit import enforce_ai
from app.core.review_decisions import (
    MAX_REPLY_BYTES, AlreadyPublished, NoReplyText, ReplyTooLong, close_alerts, decide, fits,
)
from app.core.subscription import (
    Entitlement, count_reviews, lock_business, locations_in_plan, require_location, require_room_for_review,
)
from app.routers.auth import get_current_user
from app.routers.plan_access import require_plan
from app.models.user import User
from app.models.business import Business
from app.models.location import Location
from app.models.review import Review
from app.models.settings import AISettings
from app.models.whatsapp_alert import ACCEPTED, CANCELLED, DELIVERED, FAILED, QUEUED, SENDING, UNKNOWN
from app.schemas.ids import RowId
from app.schemas.review import (
    AlertDelivery, ManualReviewCreate, ManualReviewUpdate, ReviewActionUpdate, ReviewPage, ReviewResponse,
)

router = APIRouter(prefix="/reviews", tags=["Reviews & Inbox"])

logger = logging.getLogger(__name__)


class BulkReviewActionRequest(BaseModel):
    review_ids: List[RowId] = Field(min_length=1, max_length=200)
    action: Literal["YES", "SKIP"]


def get_business(current_user: User = Depends(get_current_user)) -> Business:
    """The signed-in user's own business; the only source of tenant identity here."""
    if not current_user.businesses:
        raise HTTPException(status_code=400, detail="No business associated with this user.")
    return current_user.businesses[0]


_DELIVERY = {QUEUED: "queued", SENDING: "queued", ACCEPTED: "accepted", DELIVERED: "delivered", FAILED: "failed",
             UNKNOWN: "unknown", CANCELLED: "not_sent"}
#: Everything that still asks something of the customer; NEEDS_DECISION in src/lib/reply-stage.ts.
UNDECIDED_STAGES = ("WAITING", "EDITING", "REJECTED", "FAILED")


def _alert_delivery(r: Review) -> Optional[AlertDelivery]:
    if not r.whatsapp_alerts:
        return None
    alert = max(r.whatsapp_alerts, key=lambda a: a.id)
    return AlertDelivery(
        status=_DELIVERY[alert.delivery_status],
        reason=alert.error_code if alert.delivery_status == CANCELLED else None,
        at=alert.delivered_at or alert.sent_at,
    )


def map_review_to_response(r: Review) -> ReviewResponse:
    loc_name = r.location.name if r.location else f"Branch #{r.location_id}"
    is_google_review = r.google_review_id is not None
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
        ai_suggestions_available=(
            not is_google_review
            or (
                settings.google_review_ai_enabled_for(r.business_id, r.location_id)
                and r.google_removed_at is None
                and r.reply_stage not in ("PUBLISHED", "REPLIED_ON_GOOGLE", "UNCONFIRMED")
            )
        ),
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
        from_google=is_google_review,
        reply_stage=r.reply_stage,
        google_reply_text=r.google_reply_text,
        google_reply_violation=r.google_reply_violation,
        google_synced_at=r.google_synced_at,
        manual_source=r.manual_source,
        manual_date=r.manual_date,
        added_at=r.created_at,
        whatsapp_alert=_alert_delivery(r),
    )


async def _page_of(db: AsyncSession, matching: list, page: int, page_size: int, *order: Any) -> ReviewPage:
    # One more than asked for shows whether there is a next page.
    found = list((await db.execute(
        select(Review)
        .where(*matching)
        .options(*Review.with_details())
        .order_by(*order, Review.received_at.desc(), Review.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size + 1)
    )).scalars())

    countable = settings.GOOGLE_REVIEW_AGGREGATION_ALLOWED or not await db.scalar(
        select(select(Review.id).where(*matching, Review.google_review_id.is_not(None)).exists()))
    return ReviewPage(
        items=[map_review_to_response(r) for r in found[:page_size]],
        page=page,
        page_size=page_size,
        has_next=len(found) > page_size,
        total=await db.scalar(select(func.count()).select_from(Review).where(*matching)) if countable else None,
    )


@router.get("", response_model=ReviewPage)
async def list_reviews(
    search: Optional[str] = Query(None, max_length=200, description="Search reviewer name or review text"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment: Positive, Neutral, Negative"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by reply status: Posted, Pending, Waiting, Skipped"),
    stage: Optional[str] = Query(
        None, pattern=r"^[A-Z_]+(,[A-Z_]+)*$", max_length=200,
        description="Filter by one or more reply stages, such as WAITING,EDITING"),
    location_id: Optional[RowId] = Query(None, description="Filter by specific location ID"),
    rating: Optional[int] = Query(None, ge=1, le=5, description="Filter by number of stars"),
    source: Optional[Literal["google", "manual"]] = Query(None, description="Filter by where the review is from"),
    page: int = Query(1, ge=1, le=1_000_000),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    One page of the reviews of the current user's business, the newest first, with search and filtering.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return ReviewPage(items=[], page=page, page_size=page_size, has_next=False, total=0)

    matching = [Review.business_id == business.id]
    if location_id:
        matching.append(Review.location_id == location_id)
    if rating:
        matching.append(Review.rating == rating)
    if source:
        matching.append(Review.google_review_id.is_(None) if source == "manual" else Review.google_review_id.is_not(None))

    # PostgreSQL has no NUL characters, so there is nothing to find with one.
    term = (search or "").replace("\x00", "").strip()
    if term:
        matching.append(or_(
            Review.reviewer_name.icontains(term, autoescape=True), Review.text.icontains(term, autoescape=True)))

    if sentiment and sentiment.lower() != "all":
        matching += [func.lower(Review.sentiment) == sentiment.lower(), Review.google_review_id.is_(None)]

    if status_filter and status_filter.lower() != "all":
        if status_filter.lower() == "new":
            matching.append(Review.awaiting_reply)
        elif status_filter.lower() == "replied":
            # On Google and public, whoever wrote it.
            matching += [Review.has_google_reply, func.coalesce(Review.google_reply_state, "") != "PENDING"]
        elif status_filter.lower() == "pending approval":
            matching += [Review.reply_status.in_(["Waiting", "Pending"]), not_(Review.has_google_reply)]
        else:
            matching.append(func.lower(Review.reply_status) == status_filter.lower())

    if stage:
        matching.append(Review.reply_stage.in_(stage.split(",")))

    return await _page_of(db, matching, page, page_size)


@router.post("", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    req: ManualReviewCreate,
    background: BackgroundTasks,
    business: Business = Depends(get_business),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Add a review that the business received itself, with a drafted reply. Reviews from Google
    never come this way: see app/core/manual_reviews.py. If the AI cannot write the draft, or the
    business has used up its AI requests for now, the review is saved without one and `ai_status` is
    "failed"; regenerate-ai tries again. Requests with the same `request_id` are the same review: all
    get the one that is saved, and the AI is asked once. The answer does not wait for the WhatsApp alert;
    `whatsapp_alert` of the review shows later what became of it.
    """
    manual_reviews.refuse_google_content(req)
    location = await manual_reviews.own_location(db, business.id, req.location_id)
    if repeated := await manual_reviews.saved_before(db, business.id, req):
        return map_review_to_response(repeated)
    await require_location(db, entitlement, business.id, location.id)
    await require_room_for_review(db, entitlement, business.id)
    ai_settings = await _ai_settings(db, business.id)

    await db.commit()  # Hold no transaction while the limiter and the AI answer
    await manual_reviews.limit_changes(business.id)
    # The same review may be on its way twice, in any worker. Only one of the requests asks the AI.
    lease = ai_lease.new_review_key(business.id, req.request_id) if req.request_id else None
    holder = await ai_lease.acquire(lease) if lease else None
    try:
        if lease and (repeated := await manual_reviews.saved_before(db, business.id, req)):
            return map_review_to_response(repeated)
        await db.commit()
        # Without the AI: the review itself must not be lost.
        ai_result, sentiment_result = {"reply": "", "status": "failed"}, sentiment_from_rating(req.rating)
        # If the other request failed after all, it may have asked the AI already. Do not ask again.
        may_ask = lease is None or holder is not None
        if may_ask:
            try:
                await enforce_ai(business.id)
            except HTTPException as err:
                if err.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
                    raise
                may_ask = False  # The limit is for the AI, not for the customer's own data.
        if may_ask:
            # Reply and sentiment calls are independent; each facade has its own fallback.
            ai_result, sentiment_result = await asyncio.gather(
                generate_ai_reply(
                    review_text=req.text,
                    rating=req.rating,
                    customer_name=req.reviewer_name,
                    business_name=business.name,
                    template_fallback=False,
                    **ai_settings,
                ),
                analyze_review_sentiment(review_text=req.text, rating=req.rating),
            )

        ai_result = _only_generated(ai_result)

        # Again and locked: others may have been added while the AI was writing.
        await lock_business(db, business.id)
        if repeated := await manual_reviews.saved_before(db, business.id, req):
            return map_review_to_response(repeated)
        location = await manual_reviews.own_location(db, business.id, req.location_id, lock=True)
        await require_room_for_review(db, entitlement, business.id)

        # "Auto" records a LOCAL approval of the draft, exactly as a manual YES does. Nothing is
        # published, and the review must never claim that it was. Without a draft there is nothing to approve.
        auto_reply = (
            location.auto_reply_mode == "Auto" and req.rating >= 4 and bool(ai_result["reply"])
            and fits(ai_result["reply"])
        )
        review = manual_reviews.new_review(
            req,
            business.id,
            sentiment=sentiment_result.sentiment,
            sentiment_source=sentiment_result.source,
            sentiment_score=sentiment_result.score,
            sentiment_confidence=sentiment_result.confidence,
            user_action="YES" if auto_reply else "Pending",
            reply_status="Approved" if auto_reply else "Waiting",
            action_status="APPROVED" if auto_reply else "WAITING",
            google_posting_status="NOT_CONNECTED",
            final_reply_text=ai_result["reply"] if auto_reply else None,
            **_draft_values(ai_result),
        )
        alert = await whatsapp_outbox.queue_alert(db, review)
        db.add(review)
        await count_reviews(db, business.id, 1)
        await db.commit()
    finally:
        if holder is not None:
            await ai_lease.release(lease, holder)
    if alert is not None:
        background.add_task(whatsapp_outbox.deliver, alert.id)

    review = (await db.execute(
        select(Review).where(Review.id == review.id).options(*Review.with_details())
    )).scalar_one()
    return map_review_to_response(review)


async def _ai_settings(db: AsyncSession, business_id: int) -> Dict[str, Optional[str]]:
    row = (await db.execute(select(AISettings).where(AISettings.business_id == business_id))).scalar_one_or_none()
    return {
        "tone": row.default_tone if row else "Warm",
        "custom_instructions": row.custom_instructions if row else None,
        "language_preference": row.language_preference if row else "Auto-detect",
    }


def _only_generated(ai_result: Dict[str, Any]) -> Dict[str, Any]:
    """A draft is what an AI wrote for this review, never a standard text."""
    return ai_result if ai_result["status"] == "generated" else {"reply": "", "status": "failed"}


def _draft_values(ai_result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ai_draft": ai_result["reply"],
        "ai_engine": ai_result.get("engine"),
        "ai_model": ai_result.get("model"),
        "ai_tone": ai_result.get("tone"),
        "ai_status": ai_result.get("status"),
        "ai_generated_at": datetime.now(timezone.utc) if ai_result["reply"] else None,
    }


@router.get("/{review_id}", response_model=ReviewResponse)
async def get_review(
    review_id: RowId,
    business: Business = Depends(get_business),
    db: AsyncSession = Depends(get_db),
):
    review = (await db.execute(
        select(Review)
        .where(Review.id == review_id, Review.business_id == business.id)
        .options(*Review.with_details())
    )).scalar_one_or_none()
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found")
    return map_review_to_response(review)


@router.put("/{review_id}", response_model=ReviewResponse)
async def update_review(
    review_id: RowId,
    req: ManualReviewUpdate,
    business: Business = Depends(get_business),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """Correct a review that was added manually. The reply and the decision about it stay."""
    manual_reviews.refuse_google_content(req)
    await manual_reviews.limit_changes(business.id)
    # The location before the review, as a synchronization locks them.
    location = await manual_reviews.own_location(db, business.id, req.location_id, lock=True)
    review = await manual_reviews.own_manual_review(db, business.id, review_id)
    for location_id in {review.location_id, location.id}:
        await require_location(db, entitlement, business.id, location_id)
    manual_reviews.apply(review, req)
    review.location = location
    await db.commit()
    return map_review_to_response(review)


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: RowId,
    business: Business = Depends(get_business),
    db: AsyncSession = Depends(get_db),
):
    """Delete a review that was added manually. This needs no running plan, and it does not give
    the monthly allowance back: see count_reviews."""
    await manual_reviews.limit_changes(business.id)
    await db.delete(await manual_reviews.own_manual_review(db, business.id, review_id))
    await db.commit()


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
        .options(*Review.with_details())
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
    except ReplyTooLong:
        raise coded_error(
            422, "REPLY_TOO_LONG",
            f"This reply is too long. Google allows {MAX_REPLY_BYTES} bytes; emoji and non-English letters count as several.",
        )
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
    unchanged = without_draft = too_long = already_published = paused = 0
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
        except ReplyTooLong:
            too_long += 1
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
    if too_long:
        message += f" {too_long} not approved: the reply is too long for Google. Shorten it first."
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
        "too_long": too_long,
        "already_published": already_published,
        "paused": paused,
    }


def _basis_of_draft(r: Review) -> tuple:
    """What a draft answers, and what was decided about it."""
    return r.reviewer_name, r.rating, r.text, r.action_status, r.final_reply_text, r.google_posting_status


def _draft_of(r: Review) -> tuple:
    return r.ai_draft, r.ai_status, r.ai_generated_at


@router.post("/{review_id}/regenerate-ai", response_model=ReviewResponse)
async def regenerate_ai_reply(
    review_id: RowId,
    current_user: User = Depends(get_current_user),
    entitlement: Entitlement = Depends(require_plan),
    db: AsyncSession = Depends(get_db),
):
    """
    Generate an alternate AI reply for a specific review based on AI voice settings. If that fails,
    the review stays as it is. Of several requests at once only one asks the AI, and its draft or
    failure counts for all of them.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(Review).where(Review.id == review_id, Review.business_id == business.id).options(*Review.with_details())
    res = await db.execute(stmt)
    review = res.scalar_one_or_none()

    if not review:
        raise HTTPException(status_code=404, detail="Review not found")
    await require_location(db, entitlement, business.id, review.location_id)
    is_google_review = review.google_review_id is not None
    if is_google_review and not settings.google_review_ai_enabled_for(business.id, review.location_id):
        # The global gate stays off; only the separately allowlisted pilot can pass this check.
        raise HTTPException(
            status_code=403,
            detail={
                "detail": "AI suggestions are not available for Google reviews. Please write the reply yourself.",
                "code": "GOOGLE_REVIEW_AI_DISABLED",
            },
        )
    if is_google_review and (
        review.google_removed_at is not None
        or review.reply_stage in ("PUBLISHED", "REPLIED_ON_GOOGLE", "UNCONFIRMED")
    ):
        raise coded_error(
            409,
            "GOOGLE_REVIEW_NOT_ELIGIBLE",
            "This Google review is no longer eligible for a new AI draft.",
        )
    ai_settings = await _ai_settings(db, business.id)
    before, draft_before = _basis_of_draft(review), _draft_of(review)
    await db.commit()  # Hold no transaction while the limiter and the AI answer

    async def read_again(statement) -> Review:
        """It may have been changed or deleted since."""
        now = (await db.execute(statement.execution_options(populate_existing=True))).scalar_one_or_none()
        if now is None:
            raise HTTPException(status_code=404, detail="Review not found")
        if _basis_of_draft(now) != before:
            raise coded_error(
                409, "REVIEW_CHANGED", "This review was changed or decided while AI was writing, so the new draft was not saved.")
        return now

    unavailable = coded_error(
        503, "AI_UNAVAILABLE", "AI could not write a reply right now. Your review was not changed. Please try again.")
    lease = ai_lease.lease_key(review_id, before)
    holder = await ai_lease.acquire(lease)
    try:
        # Another request may have saved a draft since this one began. That is the answer to both.
        review = await read_again(stmt)
        if _draft_of(review) != draft_before:
            return map_review_to_response(review)
        if holder is None:
            raise unavailable
        await db.commit()
        await enforce_ai(business.id)

        ai_result = _only_generated(await generate_ai_reply(
            review_text=review.text or "",
            rating=review.rating,
            customer_name="" if is_google_review else review.reviewer_name,
            business_name=business.name,
            template_fallback=False,
            allow_provider_fallback=not is_google_review,
            **ai_settings,
        ))
        if not ai_result["reply"]:
            raise unavailable
        review = await read_again(stmt.with_for_update())
        if _draft_of(review) != draft_before:
            return map_review_to_response(review)
        for name, value in _draft_values(ai_result).items():
            setattr(review, name, value)
        await db.commit()
    finally:
        if holder is not None:
            await ai_lease.release(lease, holder)

    return map_review_to_response(review)


@router.get("/alerts/negative", response_model=ReviewPage)
async def list_negative_alerts(
    undecided: Optional[bool] = Query(None, description="Only those that still need a decision, or only the others"),
    location_id: Optional[RowId] = Query(None),
    source: Optional[Literal["google", "manual"]] = Query(None),
    sort: Literal["newest", "oldest", "rating"] = Query("newest", description="rating: the worst first"),
    page: int = Query(1, ge=1, le=1_000_000),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    One page of the reviews with 1-2 stars, and of the manual reviews with a negative sentiment.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        return ReviewPage(items=[], page=page, page_size=page_size, has_next=False, total=0)

    matching = [
        Review.business_id == business.id,
        or_(Review.rating <= 2, and_(Review.sentiment == "Negative", Review.google_review_id.is_(None))),
        # Already answered on Google and never handled here: nothing is urgent.
        or_(Review.user_action != "Pending", Review.awaiting_reply),
    ]
    if undecided is not None:
        waiting = Review.reply_stage.in_(UNDECIDED_STAGES)
        matching.append(waiting if undecided else not_(waiting))
    if location_id:
        matching.append(Review.location_id == location_id)
    if source:
        matching.append(Review.google_review_id.is_(None) if source == "manual" else Review.google_review_id.is_not(None))
    order = {"newest": (), "oldest": (Review.received_at.asc(), Review.id.asc()), "rating": (Review.rating.asc(),)}[sort]
    return await _page_of(db, matching, page, page_size, *order)

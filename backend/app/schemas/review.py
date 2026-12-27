from datetime import date, datetime, timedelta, timezone
from typing import Annotated, List, Literal, Optional
from uuid import UUID
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator

from app.schemas.ids import RowId

UserAction = Literal["Pending", "YES", "EDIT", "SKIP"]
# "Approved"/"Editing"/"Edited" were added for the WhatsApp approval flow. Existing
# members are kept so previously stored rows and the current frontend stay valid.
ReplyStatus = Literal["Waiting", "Posted", "Pending", "Skipped", "Failed", "Approved", "Editing", "Edited"]

# Canonical review lifecycle exposed to the dashboard.
ActionStatus = Literal["WAITING", "APPROVED", "EDITING", "EDITED", "SKIPPED"]
# Google Business Profile is not integrated yet, so POSTED must never be produced.
GooglePostingStatus = Literal["NOT_CONNECTED", "NOT_AVAILABLE", "PENDING", "POSTED", "FAILED"]
WhatsAppAction = Literal["YES", "EDIT", "SKIP"]
# How the customer's feedback reached the business. Google is not one of them: its reviews only
# come from its API, because its policy limits how long and for what they may be stored.
ManualSource = Literal["in_person", "phone", "email", "message", "feedback_form", "other"]


def _storable(value: str) -> str:
    if "\x00" in value:  # PostgreSQL cannot store it
        raise ValueError("must not contain NUL characters")
    return value


class ManualReviewUpdate(BaseModel):
    """A review that the business itself received. All of it is replaced."""
    location_id: RowId
    reviewer_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=255), AfterValidator(_storable)]
    rating: int = Field(ge=1, le=5)
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=5000), AfterValidator(_storable)] = ""
    review_date: Optional[date] = None  # None: not known; the day it was added is shown
    source: ManualSource
    not_from_google: Literal[True]  # The customer has to confirm it

    @field_validator("review_date")
    @classmethod
    def _plausible(cls, value: Optional[date]) -> Optional[date]:
        # It is already tomorrow in some time zones.
        if value is not None and not date(2000, 1, 1) <= value <= datetime.now(timezone.utc).date() + timedelta(days=1):
            raise ValueError("must be between the year 2000 and today")
        return value


class ManualReviewCreate(ManualReviewUpdate):
    #: Repeating a request with the same id returns the review that it saved the first time.
    request_id: Optional[UUID] = None


class ReviewBase(BaseModel):
    reviewer_name: str
    avatar_initials: Optional[str] = "EV"
    rating: int
    text: str
    review_date: Optional[str] = "Just now"
    sentiment: Optional[str] = "Positive"
    ai_draft: Optional[str] = ""
    user_action: Optional[UserAction] = "Pending"
    reply_status: Optional[ReplyStatus] = "Waiting"
    final_reply_text: Optional[str] = None
    location_id: int


class ReviewCreate(ReviewBase):
    pass


class ReviewActionUpdate(BaseModel):
    action: Literal["YES", "EDIT", "SKIP"]
    reply_text: Optional[str] = Field(default=None, max_length=5000)


class AlertDelivery(BaseModel):
    """What is known about the WhatsApp message. "accepted": handed over, not confirmed as delivered.
    "unknown": it may have been sent. "not_sent": on purpose, see `reason`."""
    status: Literal["queued", "accepted", "delivered", "failed", "unknown", "not_sent"]
    reason: Optional[str] = None
    at: Optional[datetime] = None


class ReviewResponse(BaseModel):
    id: int
    reviewer_name: str
    avatar_initials: str
    rating: int
    text: str
    review_date: str
    sentiment: Optional[str]  # None: not available for Google reviews
    ai_draft: str
    user_action: UserAction
    reply_status: ReplyStatus
    final_reply_text: Optional[str] = None
    location_id: int
    location_name: Optional[str] = None
    business_id: int
    ai_suggestions_available: bool = False
    ai_engine: Optional[str] = None
    ai_model: Optional[str] = None
    ai_tone: Optional[str] = None
    ai_status: Optional[str] = None
    ai_generated_at: Optional[datetime] = None
    sentiment_source: Optional[str] = None
    sentiment_score: Optional[float] = None
    sentiment_confidence: Optional[float] = None
    # WhatsApp YES / EDIT / SKIP approval flow. `whatsapp_action` is only set when the
    # action arrived over WhatsApp; `edited_reply` is only set for the EDIT flow.
    whatsapp_action: Optional[WhatsAppAction] = None
    action_status: ActionStatus = "WAITING"
    google_posting_status: GooglePostingStatus = "NOT_CONNECTED"
    edited_reply: Optional[str] = None
    from_google: bool = False
    reply_stage: str = "WAITING"  # Review.reply_stage
    google_reply_text: Optional[str] = None  # The reply found on Google, whoever wrote it
    google_reply_violation: Optional[str] = None  # Google's reason for a rejection
    google_synced_at: Optional[datetime] = None  # When Google last returned this review
    manual_source: Optional[ManualSource] = None  # None: from Google, or added before this was asked
    manual_date: Optional[date] = None
    added_at: Optional[datetime] = None  # When TickReply stored it
    whatsapp_alert: Optional[AlertDelivery] = None  # None: there was none

    class Config:
        from_attributes = True


class ReviewPage(BaseModel):
    items: List[ReviewResponse]
    page: int
    page_size: int
    has_next: bool
    #: None if Google reviews are among them: see app/core/review_metrics.py.
    total: Optional[int]

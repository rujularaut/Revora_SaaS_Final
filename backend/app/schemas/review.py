from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field

UserAction = Literal["Pending", "YES", "EDIT", "SKIP"]
# "Approved"/"Editing"/"Edited" were added for the WhatsApp approval flow. Existing
# members are kept so previously stored rows and the current frontend stay valid.
ReplyStatus = Literal["Waiting", "Posted", "Pending", "Skipped", "Failed", "Approved", "Editing", "Edited"]

# Canonical review lifecycle exposed to the dashboard.
ActionStatus = Literal["WAITING", "APPROVED", "EDITING", "EDITED", "SKIPPED"]
# Google Business Profile is not integrated yet, so POSTED must never be produced.
GooglePostingStatus = Literal["NOT_CONNECTED", "NOT_AVAILABLE", "PENDING", "POSTED", "FAILED"]
WhatsAppAction = Literal["YES", "EDIT", "SKIP"]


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

    class Config:
        from_attributes = True

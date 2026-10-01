from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field

UserAction = Literal["Pending", "YES", "EDIT", "SKIP"]
ReplyStatus = Literal["Waiting", "Posted", "Pending", "Skipped", "Failed"]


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
    sentiment: str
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

    class Config:
        from_attributes = True

from pydantic import BaseModel
from typing import Optional


class ReviewBase(BaseModel):
    reviewer_name: str
    avatar_initials: Optional[str] = "EV"
    rating: int
    text: str
    review_date: Optional[str] = "Just now"
    sentiment: Optional[str] = "Positive"
    ai_draft: Optional[str] = ""
    owner_action: Optional[str] = "Pending"
    reply_status: Optional[str] = "Waiting"
    final_reply_text: Optional[str] = None
    location_id: int


class ReviewCreate(ReviewBase):
    pass


class ReviewActionUpdate(BaseModel):
    action: str  # YES, EDIT, SKIP
    reply_text: Optional[str] = None


class ReviewResponse(BaseModel):
    id: int
    reviewer_name: str
    avatar_initials: str
    rating: int
    text: str
    review_date: str
    sentiment: str
    ai_draft: str
    owner_action: str
    reply_status: str
    final_reply_text: Optional[str] = None
    location_id: int
    location_name: Optional[str] = None
    business_id: int

    class Config:
        from_attributes = True

from pydantic import BaseModel, Field
from typing import Optional


class LocationBase(BaseModel):
    name: str = Field(max_length=255)
    address: str = Field(max_length=500)
    city: str = Field(max_length=100)
    country: Optional[str] = Field(default="India", max_length=100)
    auto_reply_mode: Optional[str] = Field(default="Safe", max_length=50)
    whatsapp: Optional[str] = Field(default=None, max_length=50)


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    address: Optional[str] = Field(default=None, max_length=500)
    city: Optional[str] = Field(default=None, max_length=100)
    country: Optional[str] = Field(default=None, max_length=100)
    auto_reply_mode: Optional[str] = Field(default=None, max_length=50)
    whatsapp: Optional[str] = Field(default=None, max_length=50)


class LocationResponse(BaseModel):
    id: int
    name: str
    address: str
    city: str
    country: str
    # None: unavailable, see app/core/review_metrics.py. No rating also means no reviews.
    rating: Optional[float] = None
    total_reviews: Optional[int] = None
    pending_replies: Optional[int] = None
    negative_reviews: Optional[int] = None
    auto_reply_mode: str
    whatsapp: Optional[str] = None
    status: str
    # False: paused, because the plan covers fewer locations than there are.
    in_plan: bool = True
    business_id: int

    class Config:
        from_attributes = True

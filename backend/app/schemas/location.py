from pydantic import BaseModel
from typing import Optional


class LocationBase(BaseModel):
    name: str
    address: str
    city: str
    country: Optional[str] = "India"
    auto_reply_mode: Optional[str] = "Safe"
    whatsapp: Optional[str] = None


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    auto_reply_mode: Optional[str] = None
    whatsapp: Optional[str] = None
    status: Optional[str] = None


class LocationResponse(BaseModel):
    id: int
    name: str
    address: str
    city: str
    country: str
    rating: float
    total_reviews: int
    pending_replies: int
    negative_reviews: int
    auto_reply_mode: str
    whatsapp: Optional[str] = None
    status: str
    business_id: int

    class Config:
        from_attributes = True

from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field


class OfferBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=255, description="Title of the offer")
    description: Optional[str] = Field(None, max_length=1000, description="Detailed offer terms or description")
    discount: str = Field("10% OFF", max_length=100, description="Discount amount or string (e.g. 20% OFF)")
    code: str = Field(..., min_length=2, max_length=50, description="Promo code for redemption")
    valid_until: Optional[str] = Field("Valid for 30 days", max_length=100, description="Expiration date or text")
    platform: str = Field("Google & WhatsApp", max_length=50, description="Platform channels")
    is_active: bool = Field(True, description="Whether the offer is active")


class OfferCreate(OfferBase):
    pass


class OfferUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    discount: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    valid_until: Optional[str] = Field(None, max_length=100)
    platform: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None


class OfferResponse(OfferBase):
    id: int
    business_id: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True

from typing import Optional, List, Any
from pydantic import BaseModel
from datetime import datetime


class PlanBase(BaseModel):
    name: str
    slug: str
    price_inr: int
    price_usd: int
    locations_limit: int = 1
    reviews_limit: int = 500
    features: List[str] = []
    is_active: bool = True


class PlanCreate(PlanBase):
    pass


class PlanUpdate(BaseModel):
    name: Optional[str] = None
    price_inr: Optional[int] = None
    price_usd: Optional[int] = None
    locations_limit: Optional[int] = None
    reviews_limit: Optional[int] = None
    features: Optional[List[str]] = None
    is_active: Optional[bool] = None


class PlanResponse(PlanBase):
    id: str

    class Config:
        from_attributes = True


class CouponBase(BaseModel):
    code: str
    discount_text: str
    discount_percent: int = 0
    valid_till: str = "31 Dec 2026"
    is_active: bool = True


class CouponCreate(CouponBase):
    pass


class CouponResponse(CouponBase):
    id: str
    uses_count: int

    class Config:
        from_attributes = True


class AdminUserItem(BaseModel):
    id: str
    name: str
    email: str
    role: str
    business_name: Optional[str] = None
    business_category: Optional[str] = None
    locations_count: int = 0
    plan: str = "Growth"
    payment_status: str = "Active"
    connected: bool = True
    country: str = "India"
    status: str = "Active"
    created_at: Optional[datetime] = None


class AdminOverviewStats(BaseModel):
    total_users: int
    active_paid: int
    trial_users: int
    cancelled_users: int
    total_businesses: int
    total_locations: int
    reviews_per_month: int
    replies_per_month: int
    monthly_revenue_inr: int
    razorpay_revenue_inr: int
    net_profit_inr: int
    recent_signups: List[AdminUserItem]

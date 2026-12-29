from datetime import date, datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

from app.core.plans import ANNUAL_DISCOUNT_PERCENT
from app.schemas.text import Storable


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
    name: Annotated[str, Storable] = Field(min_length=1, max_length=100)
    slug: str = Field(max_length=50, pattern=r"^[a-z0-9][a-z0-9-]*$")
    price_inr: int = Field(ge=0, le=10_000_000)
    price_usd: int = Field(ge=0, le=10_000_000)
    locations_limit: int = Field(default=1, ge=1, le=100_000)
    reviews_limit: int = Field(default=500, ge=1, le=100_000_000)
    features: List[Annotated[str, Storable]] = []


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

    @computed_field
    @property
    def price_inr_annual(self) -> float:
        """For one year, as app/core/plans.py calculates it."""
        return self.price_inr * 12 * (100 - ANNUAL_DISCOUNT_PERCENT) / 100

    class Config:
        from_attributes = True


class DisputeDecision(BaseModel):
    dispute_id: str = Field(min_length=1, max_length=100)
    #: "restore": the customer gets the plan back, with the paused time. "end": it is over.
    outcome: Literal["restore", "end"]


class DisputeCheck(BaseModel):
    """What Razorpay says about a dispute and its payment."""
    dispute_status: str
    payment_status: str
    amount_deducted: Optional[float]
    amount_refunded: float
    needs_decision: bool


class CouponCreate(BaseModel):
    """Always for monthly billing: a year already has its discount."""
    code: str = Field(min_length=3, max_length=50)
    discount_type: Literal["percent", "fixed"] = "percent"
    # Not 100: Razorpay cannot take a payment of nothing, so it could never be used.
    discount_percent: int = Field(default=0, ge=0, le=99)
    discount_amount_inr: Optional[int] = Field(default=None, ge=1, le=10_000_000)
    valid_until: Optional[date] = None
    max_uses: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    max_uses_per_user: Optional[int] = Field(default=1, ge=1, le=1000)
    plan_slugs: Optional[List[str]] = Field(default=None, max_length=50)
    first_purchase_only: bool = False
    note: Annotated[str, Storable] = Field(default="", max_length=100)

    @field_validator("code")
    @classmethod
    def one_way_to_write_it(cls, value: str) -> str:
        value = value.strip().upper()
        if len(value) < 3 or not value.isascii() or not value.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Use at least 3 letters, digits, - or _")
        return value

    @field_validator("plan_slugs")
    @classmethod
    def none_for_all(cls, value: Optional[list]) -> Optional[list]:
        return sorted(set(value)) if value else None

    @model_validator(mode="after")
    def one_discount(self):
        fixed = self.discount_type == "fixed"
        if fixed != (self.discount_amount_inr is not None) or fixed == (self.discount_percent > 0):
            raise ValueError("Give either a percentage or a fixed amount, matching discount_type")
        return self


class CouponResponse(BaseModel):
    id: str
    code: str
    description: str  # What customers read
    note: str
    max_uses: Optional[int]
    max_uses_per_user: Optional[int]
    uses_count: int
    status: Literal["active", "expired", "used_up", "off"]


class AdminUserItem(BaseModel):
    id: str
    name: str
    email: str
    role: str
    business_name: Optional[str] = None
    business_category: Optional[str] = None
    locations_count: int = 0
    plan: Optional[str] = None  # None for administrators
    payment_status: Optional[str] = None
    connected: bool = False  # Google
    country: str = "India"
    status: str = "Active"
    created_at: Optional[datetime] = None


class AdminOverviewStats(BaseModel):
    total_users: int
    # Money is None unless Razorpay runs in live mode: a test payment is no revenue.
    payments_live: bool
    paid_users: Optional[int]
    payments_to_review: int
    trial_users: int
    ended_users: int
    total_businesses: int
    total_locations: int
    reviews_per_month: Optional[int]  # None: unavailable, see app/core/review_metrics.py
    replies_per_month: int
    revenue_total_inr: Optional[float]
    revenue_30_days_inr: Optional[float]
    recent_signups: List[AdminUserItem]


class AdminPaymentItem(BaseModel):
    id: int
    invoice_number: str
    customer: str
    business: Optional[str]
    plan_name: str
    billing_cycle: str
    currency: str
    amount: float
    coupon: Optional[str]
    method: Optional[str]
    status: str
    message: Optional[str]
    amount_refunded: float
    credit: float
    can_end: bool  # A plan that is running or waiting
    dispute_id: Optional[str]
    created_at: datetime
    paid_at: Optional[datetime]


class AdminTicketItem(BaseModel):
    id: int
    subject: str
    category: str
    description: str
    priority: str
    status: str
    user_email: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class AdminAuditItem(BaseModel):
    id: int
    occurred_at: datetime
    actor_id: Optional[int]
    actor_email: Optional[str]
    action: str
    target_type: Optional[str]
    target_id: Optional[str]
    outcome: str

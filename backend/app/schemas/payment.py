"""
Revora SaaS — Payment / Billing Schemas (Engineer 2).

Pydantic v2 request/response models for Plans and Coupons.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ══════════════════════════════════════════════════════════════
#  PLAN SCHEMAS
# ══════════════════════════════════════════════════════════════


class PlanCreate(BaseModel):
    """Request body for creating a new subscription plan."""

    name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        examples=["Starter"],
        description="Display name of the plan",
    )
    price_inr: int = Field(
        ...,
        gt=0,
        examples=[29900],
        description="Price in paise (₹299 = 29900)",
    )
    review_limit: int = Field(
        ...,
        gt=0,
        examples=[50],
        description="Monthly AI review-reply limit",
    )


class PlanResponse(BaseModel):
    """Response body for a subscription plan."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price_inr: int
    review_limit: int
    is_active: bool
    created_at: datetime


# ══════════════════════════════════════════════════════════════
#  COUPON SCHEMAS
# ══════════════════════════════════════════════════════════════


class CouponCreate(BaseModel):
    """Request body for creating a new coupon."""

    code: str = Field(
        ...,
        min_length=3,
        max_length=50,
        examples=["LAUNCH20"],
        description="Unique coupon code (stored uppercase)",
    )
    discount_percentage: int = Field(
        ...,
        ge=1,
        le=100,
        examples=[20],
        description="Discount percentage (1–100)",
    )
    max_uses: int = Field(
        ...,
        gt=0,
        examples=[100],
        description="Maximum number of times the coupon can be redeemed",
    )
    valid_until: datetime | None = Field(
        default=None,
        description="Optional expiry date (ISO 8601). Null = never expires.",
    )


class CouponResponse(BaseModel):
    """Response body for a coupon."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    discount_percentage: int
    max_uses: int
    current_uses: int
    is_active: bool
    valid_until: datetime | None
    created_at: datetime


class CouponValidateResponse(BaseModel):
    """Response body for coupon validation."""

    is_valid: bool
    code: str
    discount_percentage: int = 0
    reason: str | None = None

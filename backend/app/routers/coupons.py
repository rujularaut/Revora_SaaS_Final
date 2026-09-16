from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.models.admin import Coupon
from app.schemas.admin import CouponResponse

router = APIRouter(prefix="/coupons", tags=["Coupons"])


class ValidateCouponRequest(BaseModel):
    code: str = Field(min_length=1)
    plan_slug: Optional[str] = "growth"
    billing_cycle: Optional[str] = "monthly"


class ValidateCouponResponse(BaseModel):
    valid: bool
    code: str
    discount_percent: int
    discount_text: str
    message: str


async def ensure_coupons_exist(db: AsyncSession):
    res = await db.execute(select(Coupon))
    existing = res.scalars().all()
    if not existing:
        defaults = [
            Coupon(code="WELCOME50", discount_text="50% off first month", discount_percent=50, valid_till="31 Dec 2026", uses_count=142, is_active=True),
            Coupon(code="ANNUAL20", discount_text="20% off annual billing", discount_percent=20, valid_till="31 Dec 2026", uses_count=89, is_active=True),
            Coupon(code="FOUNDER100", discount_text="100% off 3-month beta pass", discount_percent=100, valid_till="30 Jun 2026", uses_count=35, is_active=True),
            Coupon(code="SCALEFAST", discount_text="15% discount on Scale plan", discount_percent=15, valid_till="15 Nov 2026", uses_count=61, is_active=True),
        ]
        db.add_all(defaults)
        await db.commit()


@router.get("", response_model=List[CouponResponse])
async def list_public_coupons(db: AsyncSession = Depends(get_db)):
    """
    Get all active coupon offers for users.
    """
    await ensure_coupons_exist(db)
    result = await db.execute(select(Coupon).where(Coupon.is_active == True))
    return result.scalars().all()


@router.post("/validate", response_model=ValidateCouponResponse)
async def validate_coupon(req: ValidateCouponRequest, db: AsyncSession = Depends(get_db)):
    """
    Validate a coupon code and calculate discount applicability.
    """
    await ensure_coupons_exist(db)
    code_cleaned = req.code.strip().upper()
    result = await db.execute(select(Coupon).where(Coupon.code == code_cleaned, Coupon.is_active == True))
    coupon = result.scalar_one_or_none()

    if not coupon:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Coupon code '{code_cleaned}' is invalid or has expired.",
        )

    return ValidateCouponResponse(
        valid=True,
        code=coupon.code,
        discount_percent=coupon.discount_percent,
        discount_text=coupon.discount_text,
        message=f"Coupon '{coupon.code}' applied! You get {coupon.discount_text}.",
    )

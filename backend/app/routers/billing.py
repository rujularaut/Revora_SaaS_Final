"""
Revora SaaS — Billing Router (Engineer 2).

CRUD endpoints for Plans and Coupons.

Routes:
    POST /admin/plans          – Create a plan        (admin only)
    GET  /plans                – List active plans     (public)
    POST /admin/coupons        – Create a coupon       (admin only)
    GET  /admin/coupons        – List all coupons      (admin only)
    POST /admin/coupons/{code}/validate – Validate a coupon (admin only)
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import RevoraException
from app.core.security import MockAdminUser, require_admin
from app.models.subscription import Coupon, Plan
from app.schemas.payment import (
    CouponCreate,
    CouponResponse,
    CouponValidateResponse,
    PlanCreate,
    PlanResponse,
)

router = APIRouter(tags=["Billing"])


# ══════════════════════════════════════════════════════════════
#  PLANS
# ══════════════════════════════════════════════════════════════


@router.post(
    "/admin/plans",
    response_model=PlanResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new subscription plan",
)
async def create_plan(
    payload: PlanCreate,
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> Plan:
    """Create a new subscription plan. Admin only."""
    plan = Plan(
        name=payload.name,
        price_inr=payload.price_inr,
        review_limit=payload.review_limit,
    )
    db.add(plan)
    try:
        await db.commit()
        await db.refresh(plan)
    except IntegrityError:
        await db.rollback()
        raise RevoraException(
            status_code=409,
            detail=f"A plan with name '{payload.name}' already exists",
            code="PLAN_ALREADY_EXISTS",
        )
    return plan


@router.get(
    "/plans",
    response_model=list[PlanResponse],
    summary="List all active plans (public)",
)
async def list_plans(
    db: AsyncSession = Depends(get_db),
) -> list[Plan]:
    """Return all active plans — used by the frontend pricing page."""
    result = await db.execute(
        select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.price_inr)
    )
    return list(result.scalars().all())


# ══════════════════════════════════════════════════════════════
#  COUPONS
# ══════════════════════════════════════════════════════════════


@router.post(
    "/admin/coupons",
    response_model=CouponResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new coupon",
)
async def create_coupon(
    payload: CouponCreate,
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> Coupon:
    """Create a new promotional coupon. Admin only."""
    coupon = Coupon(
        code=payload.code.upper(),
        discount_percentage=payload.discount_percentage,
        max_uses=payload.max_uses,
        valid_until=payload.valid_until,
    )
    db.add(coupon)
    try:
        await db.commit()
        await db.refresh(coupon)
    except IntegrityError:
        await db.rollback()
        raise RevoraException(
            status_code=409,
            detail=f"A coupon with code '{payload.code.upper()}' already exists",
            code="COUPON_ALREADY_EXISTS",
        )
    return coupon


@router.get(
    "/admin/coupons",
    response_model=list[CouponResponse],
    summary="List all coupons",
)
async def list_coupons(
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> list[Coupon]:
    """Return all coupons (active and inactive). Admin only."""
    result = await db.execute(select(Coupon).order_by(Coupon.created_at.desc()))
    return list(result.scalars().all())


@router.post(
    "/admin/coupons/{code}/validate",
    response_model=CouponValidateResponse,
    summary="Validate a coupon code",
)
async def validate_coupon(
    code: str,
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> CouponValidateResponse:
    """
    Check if a coupon code is currently valid.

    Validation rules:
        1. Coupon exists
        2. ``is_active`` is True
        3. ``current_uses < max_uses``
        4. ``valid_until`` is None or in the future
    """
    result = await db.execute(
        select(Coupon).where(Coupon.code == code.upper())
    )
    coupon = result.scalar_one_or_none()

    if coupon is None:
        return CouponValidateResponse(
            is_valid=False, code=code.upper(), reason="Coupon not found"
        )

    if not coupon.is_active:
        return CouponValidateResponse(
            is_valid=False, code=coupon.code, reason="Coupon is deactivated"
        )

    if coupon.current_uses >= coupon.max_uses:
        return CouponValidateResponse(
            is_valid=False, code=coupon.code, reason="Coupon usage limit reached"
        )

    if coupon.valid_until and coupon.valid_until < datetime.now(timezone.utc):
        return CouponValidateResponse(
            is_valid=False, code=coupon.code, reason="Coupon has expired"
        )

    return CouponValidateResponse(
        is_valid=True,
        code=coupon.code,
        discount_percentage=coupon.discount_percentage,
    )

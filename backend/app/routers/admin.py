"""
Revora SaaS — Admin Dashboard Router (Engineer 2).

Monitoring endpoints for internal admin use.
All routes query the real database — if no data exists, empty results are returned.

Routes:
    GET /admin/users       – List all users         (admin only)
    GET /admin/businesses  – List all businesses    (admin only)
    GET /admin/stats       – Platform statistics    (admin only)
"""

from fastapi import APIRouter, Depends
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import MockAdminUser, require_admin
from app.models.business import Business
from app.models.subscription import Plan
from app.models.user import User
from app.schemas.admin import (
    AdminStatsResponse,
    BusinessListResponse,
    UserListResponse,
)

router = APIRouter(prefix="/admin", tags=["Admin Dashboard"])


# ══════════════════════════════════════════════════════════════
#  ROUTES
# ══════════════════════════════════════════════════════════════


@router.get(
    "/users",
    response_model=list[UserListResponse],
    summary="List all users",
)
async def list_users(
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> list[User]:
    """Return all registered users from the database."""
    result = await db.execute(
        select(User).order_by(User.created_at.desc())
    )
    return list(result.scalars().all())


@router.get(
    "/businesses",
    response_model=list[BusinessListResponse],
    summary="List all businesses",
)
async def list_businesses(
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> list[dict]:
    """Return all registered businesses with owner email from the database."""
    stmt: Select = (
        select(
            Business.id,
            Business.name,
            User.email.label("owner_email"),
            Business.location_count,
            Business.subscription_plan,
            Business.is_active,
            Business.created_at,
        )
        .join(User, Business.owner_id == User.id)
        .order_by(Business.created_at.desc())
    )
    result = await db.execute(stmt)
    rows = result.all()
    return [row._asdict() for row in rows]


@router.get(
    "/stats",
    response_model=AdminStatsResponse,
    summary="Platform statistics",
)
async def get_stats(
    db: AsyncSession = Depends(get_db),
    _admin: MockAdminUser = Depends(require_admin),
) -> dict:
    """Return real aggregate platform statistics from the database."""
    total_users = (
        await db.execute(select(func.count(User.id)))
    ).scalar_one()

    total_businesses = (
        await db.execute(select(func.count(Business.id)))
    ).scalar_one()

    active_subscriptions = (
        await db.execute(
            select(func.count(Business.id)).where(
                Business.subscription_plan.is_not(None),
                Business.is_active.is_(True),
            )
        )
    ).scalar_one()

    # Calculate real monthly revenue based on active businesses subscribed to a plan
    monthly_revenue = (
        await db.execute(
            select(func.coalesce(func.sum(Plan.price_inr), 0))
            .select_from(Business)
            .join(Plan, Business.subscription_plan == Plan.name)
            .where(
                Business.is_active.is_(True),
                Plan.is_active.is_(True),
            )
        )
    ).scalar_one()

    return {
        "total_users": total_users,
        "total_businesses": total_businesses,
        "active_subscriptions": active_subscriptions,
        "monthly_revenue_inr": monthly_revenue,
    }

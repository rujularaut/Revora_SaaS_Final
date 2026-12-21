from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import or_, select

from app.core.database import get_db
from app.core.plans import TRIAL_PLAN, ensure_plans_exist
from app.core.subscription import confirmed_payments, may_renew_starter
from app.models.admin import Plan
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.admin import PlanResponse

router = APIRouter(prefix="/plans", tags=["Plans"])


@router.get("", response_model=List[PlanResponse])
async def list_plans(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """
    The plans that this customer can buy, the cheapest first: those that are sold, and Starter for
    those who already have it. Only for signed-in users while prices are provisional.
    """
    await ensure_plans_exist(db)
    for_sale = Plan.is_active.is_(True)
    if may_renew_starter(await confirmed_payments(db, [current_user.id])):
        for_sale = or_(for_sale, Plan.slug == TRIAL_PLAN)
    plans = (await db.execute(select(Plan).where(for_sale).order_by(Plan.price_inr))).scalars().all()
    return plans

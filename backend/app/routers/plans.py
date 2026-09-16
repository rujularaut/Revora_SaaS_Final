from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.models.admin import Plan
from app.schemas.admin import PlanResponse

router = APIRouter(prefix="/plans", tags=["Plans"])


async def ensure_plans_exist(db: AsyncSession):
    res = await db.execute(select(Plan))
    existing = res.scalars().all()
    if not existing:
        defaults = [
            Plan(
                name="Starter",
                slug="starter",
                price_inr=1999,
                price_usd=29,
                locations_limit=1,
                reviews_limit=500,
                features=["1 Google Location", "AI Draft & Approvals", "WhatsApp Notification", "Standard Response Speed"],
                is_active=True,
            ),
            Plan(
                name="Growth",
                slug="growth",
                price_inr=4999,
                price_usd=69,
                locations_limit=5,
                reviews_limit=2500,
                features=["Up to 5 Locations", "Instant WhatsApp 1-Click YES", "Auto-Pilot for 5★ Reviews", "Priority Tone Tuning"],
                is_active=True,
            ),
            Plan(
                name="Scale",
                slug="scale",
                price_inr=9999,
                price_usd=139,
                locations_limit=20,
                reviews_limit=10000,
                features=["Unlimited Locations", "Dedicated AI Model Fine-Tuning", "Multi-Manager WhatsApp routing", "Dedicated Account Manager"],
                is_active=True,
            ),
        ]
        db.add_all(defaults)
        await db.commit()


@router.get("", response_model=List[PlanResponse])
async def list_public_plans(db: AsyncSession = Depends(get_db)):
    """
    Get all active subscription plans (accessible to all authenticated users).
    """
    await ensure_plans_exist(db)
    result = await db.execute(select(Plan).where(Plan.is_active == True))
    plans = result.scalars().all()
    return plans

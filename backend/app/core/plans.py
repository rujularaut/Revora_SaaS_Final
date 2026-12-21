"""The plan catalogue. Prices and limits live in the `plans` table; what is here only fills an
empty table with the values this project has used from the start."""
from decimal import Decimal
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import Plan

TRIAL_PLAN = "starter"
BILLING_CYCLES = ("monthly", "annual")
PERIOD_DAYS = {"monthly": 30, "annual": 365}
PERIOD_SECONDS = {cycle: days * 86400 for cycle, days in PERIOD_DAYS.items()}
#: A year costs twelve months less this. No coupon can be added to it.
ANNUAL_DISCOUNT_PERCENT = 20
FEATURES = ["AI drafts and approvals", "WhatsApp alerts for negative reviews you add"]


def default_plans() -> List[Plan]:
    rows = (("Starter", "starter", 1999, 29, 1, 500), ("Growth", "growth", 4999, 69, 5, 2500),
            ("Pro", "scale", 9999, 139, 20, 10000))
    return [
        Plan(name=name, slug=slug, price_inr=inr, price_usd=usd, locations_limit=locations, reviews_limit=reviews,
             features=list(FEATURES), is_active=slug != TRIAL_PLAN)  # Starter is only renewed
        for name, slug, inr, usd, locations, reviews in rows
    ]


async def ensure_plans_exist(db: AsyncSession) -> None:
    if (await db.execute(select(Plan.id).limit(1))).first():
        return
    db.add_all(default_plans())
    try:
        await db.commit()
    except IntegrityError:  # Another request filled it at the same moment
        await db.rollback()


async def plans_by_slug(db: AsyncSession) -> Dict[str, Plan]:
    """Also the plans that are no longer sold: customers keep what they paid for."""
    plans = (await db.execute(select(Plan))).scalars().all() or default_plans()
    return {plan.slug: plan for plan in plans}


def price_paise(plan: Plan, billing_cycle: str) -> int:
    """The price of one period in paise, before any coupon."""
    if billing_cycle == "annual":
        return plan.price_inr * 12 * (100 - ANNUAL_DISCOUNT_PERCENT)
    return plan.price_inr * 100


def rupees(paise: int) -> str:
    return f"₹{Decimal(paise) / 100:,.2f}".removesuffix(".00")

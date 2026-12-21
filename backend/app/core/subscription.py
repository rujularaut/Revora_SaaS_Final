"""What a customer may use right now, and the limits of their plan. Everything that needs a
running plan asks here; the website only shows the result.

* Access comes from payments that Razorpay confirmed, or from a trial that is still running.
* Each payment buys one period. Nothing renews by itself, so access ends with the last period.
* Without access everything stays readable and can be deleted, but nothing new is made or sent.
"""
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Set

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import coded_error
from app.core.plans import PERIOD_SECONDS, TRIAL_PLAN, plans_by_slug
from app.models.admin import Plan
from app.models.billing import INVOICE_PAID, Invoice, MonthlyUsage
from app.models.business import Business
from app.models.location import Location
from app.models.user import User


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite, used by the verify_*.py scripts, returns times without their zone."""
    return value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value


# --- Periods ------------------------------------------------------------------


def rank_of(plan: Optional[Plan]) -> int:
    """Which of two plans is the higher one: the one that costs more."""
    return plan.price_inr if plan else 0


def schedule(payments: Iterable[Invoice], plans: Dict[str, Plan], now: datetime) -> None:
    """Give every confirmed payment its period. Call it with all payments of the customer after
    any of them changed, while the customer is locked; repeating it changes nothing.

    Buying the same or a lower plan adds a period after the running ones. A higher plan starts at
    once; app/core/credits.py has ended the lower ones by then. Periods that have begun stay as
    they are. If one is refunded, the later ones move forward.
    """
    entitling = [p for p in payments if p.entitles]
    placed = [p for p in entitling if p.period_start is not None and p.period_start <= now]
    waiting = [p for p in entitling if p not in placed]
    waiting.sort(key=lambda p: (-rank_of(plans.get(p.plan_slug)), p.paid_at, p.id))
    for payment in waiting:
        rank = rank_of(plans.get(payment.plan_slug))
        ends = [q.period_end for q in placed if rank_of(plans.get(q.plan_slug)) >= rank]
        payment.period_start = max([now, *ends])
        payment.period_end = payment.period_start + timedelta(
            seconds=PERIOD_SECONDS[payment.billing_cycle] + (payment.extra_seconds or 0))
        placed.append(payment)


def current_payment(payments: Iterable[Invoice], plans: Dict[str, Plan], at: datetime) -> Optional[Invoice]:
    """The payment that the plan runs on at this moment: of the running ones, that of the highest plan."""
    running = [p for p in payments if p.entitles and p.period_start is not None and p.period_start <= at < p.period_end]
    return max(running, key=lambda p: (rank_of(plans.get(p.plan_slug)), p.period_end, p.id), default=None)


def pause_start(payments: List[Invoice], plans: Dict[str, Plan], now: datetime) -> Optional[datetime]:
    """Since when the plan runs on disputed money, or None. A dispute about a period that is over
    or has not begun pauses nothing; the second kind does once that period begins."""
    starts = []
    for p in payments:
        if p.disputed_since is None or not p.entitles or p.period_start is None:
            continue
        first = max(p.disputed_since, p.period_start)
        # It can also take over later, when a higher plan ends.
        moments = [first] + sorted(q.period_end for q in payments if q.period_end is not None and q.period_end > first)
        starts += [at for at in moments if at <= now and current_payment(payments, plans, at) is p][:1]
    return min(starts, default=None)


def paused_since(user: User, payments: List[Invoice], plans: Dict[str, Plan], now: datetime) -> Optional[datetime]:
    return _aware(user.billing_held_since) or pause_start(payments, plans, now)


def may_renew_starter(payments: Iterable[Invoice]) -> bool:
    """Starter is not sold any more, but whoever has it keeps it: customers whose latest paid plan
    is Starter can buy it again on the same terms, also after it ended. A payment that went back
    completely does not count."""
    paid = [p for p in payments if p.verified_at is not None and p.status == INVOICE_PAID
            and p.dispute_status != "lost" and p.period_start is not None]
    return bool(paid) and max(paid, key=lambda p: (p.period_start, p.id)).plan_slug == TRIAL_PLAN


async def confirmed_payments(db: AsyncSession, user_ids: Iterable[int]) -> List[Invoice]:
    return list((await db.execute(
        select(Invoice).where(Invoice.user_id.in_(list(user_ids)), Invoice.verified_at.is_not(None))
    )).scalars())


# --- Access -------------------------------------------------------------------


@dataclass(frozen=True)
class Entitlement:
    #: "unverified": a plan that an older version activated without a payment. It ends normally.
    kind: str  # trial | paid | unverified
    has_access: bool
    plan: Plan
    billing_cycle: Optional[str]
    ends_at: Optional[datetime]
    upcoming: List[Invoice] = field(default_factory=list)  # Paid periods of another plan that start later
    #: All paid periods that start later, also those that extend the running plan.
    future: List[Invoice] = field(default_factory=list)
    #: The locations the customer chose for the running period, if it covers fewer than there are.
    location_ids: Optional[List[int]] = None
    #: The payment for the running plan is disputed: no access, and the paid time stands still.
    on_hold: bool = False


def entitlement_of(user: User, payments: List[Invoice], plans: Dict[str, Plan], now: datetime) -> Entitlement:
    held_since = paused_since(user, payments, plans, now)
    if held_since is None:
        return _entitlement_at(user, payments, plans, now)
    return replace(_entitlement_at(user, payments, plans, held_since), has_access=False, on_hold=True)


def _entitlement_at(user: User, payments: List[Invoice], plans: Dict[str, Plan], now: datetime) -> Entitlement:
    def plan(slug: Optional[str]) -> Plan:
        return plans.get(slug or "") or plans.get(TRIAL_PLAN) or min(plans.values(), key=rank_of)

    periods = sorted((p for p in payments if p.entitles and p.period_start), key=lambda p: p.period_start)
    current = current_payment(periods, plans, now)
    if current is not None:
        ends_at, later = current.period_end, []
        for period in periods:
            if period.period_start <= now:
                continue
            if period.plan_slug == current.plan_slug and period.period_start <= ends_at:
                ends_at = max(ends_at, period.period_end)
            else:
                later.append(period)
        return Entitlement(
            "paid", True, plan(current.plan_slug), current.billing_cycle, ends_at, later,
            [p for p in periods if p.period_start > now], current.location_ids,
        )

    trial_end = _aware(user.trial_ends_at)
    on_trial = trial_end is not None and trial_end > now
    if user.subscription_status == "active" and not payments:
        legacy_end = _aware(user.subscription_renews_at)
        has_access = legacy_end is not None and legacy_end > now
        if has_access or not on_trial:
            return Entitlement("unverified", has_access, plan(user.current_plan_slug), user.billing_cycle, legacy_end)
    if on_trial:
        return Entitlement("trial", True, plan(TRIAL_PLAN), None, trial_end)
    if periods:
        last = max(periods, key=lambda p: p.period_end)
        return Entitlement("paid", False, plan(last.plan_slug), last.billing_cycle, last.period_end)
    return Entitlement("trial", False, plan(TRIAL_PLAN), None, trial_end)


async def get_entitlement(db: AsyncSession, user: User) -> Entitlement:
    return entitlement_of(user, await confirmed_payments(db, [user.id]), await plans_by_slug(db), now_utc())


def no_access_error(entitlement: Entitlement) -> HTTPException:
    if entitlement.on_hold:
        return coded_error(
            402, "PAYMENT_DISPUTED",
            "The payment for your current plan is disputed, so the plan is paused until that is decided. Your data is still here.",
        )
    trial = entitlement.kind == "trial"
    return coded_error(
        402,
        "TRIAL_ENDED" if trial else "PLAN_ENDED",
        f"Your {'trial' if trial else 'plan'} has ended. Your data is still here; choose a plan under Billing to continue.",
    )


async def access_problem(db: AsyncSession, business_id: int, location_id: int) -> Optional[HTTPException]:
    """For work that starts without a session, such as an answer over WhatsApp."""
    user = (await db.execute(
        select(User).join(Business, Business.user_id == User.id).where(Business.id == business_id)
    )).scalar_one()
    entitlement = await get_entitlement(db, user)
    if not entitlement.has_access:
        return no_access_error(entitlement)
    try:
        await require_location(db, entitlement, business_id, location_id)
    except HTTPException as exc:
        return exc
    return None


# --- Limits -------------------------------------------------------------------


async def lock_business(db: AsyncSession, business_id: int) -> None:
    """Requests that use up a limit of this business wait for each other. Take it before any
    other lock. It does not hold up inserts that only refer to the business."""
    await db.execute(select(Business.id).where(Business.id == business_id).with_for_update(key_share=True))


async def location_ids_of(db: AsyncSession, business_id: int) -> List[int]:
    """The oldest first, and always in the same order."""
    return list((await db.execute(
        select(Location.id).where(Location.business_id == business_id).order_by(Location.created_at, Location.id)
    )).scalars())


def locations_to_keep(location_ids: List[int], chosen: Optional[List[int]], limit: int) -> List[int]:
    """The locations that work on a plan with room for `limit`: those the customer chose, then
    the oldest. The others pause; nothing is deleted. Deleting one makes room for the next."""
    chosen_first = [i for i in location_ids if i in (chosen or ())]
    return (chosen_first + [i for i in location_ids if i not in chosen_first])[:limit]


async def locations_in_plan(db: AsyncSession, business_id: int, entitlement: Entitlement) -> Set[int]:
    return set(locations_to_keep(
        await location_ids_of(db, business_id), entitlement.location_ids, entitlement.plan.locations_limit))


def _locations(plan: Plan) -> str:
    return f"{plan.locations_limit} location{'' if plan.locations_limit == 1 else 's'}"


async def require_location(db: AsyncSession, entitlement: Entitlement, business_id: int, location_id: int) -> None:
    if location_id not in await locations_in_plan(db, business_id, entitlement):
        raise coded_error(
            403, "LOCATION_NOT_IN_PLAN",
            f"This location is paused: the {entitlement.plan.name} plan covers {_locations(entitlement.plan)}.",
        )


async def require_room_for_location(db: AsyncSession, entitlement: Entitlement, business_id: int) -> None:
    """Call it in the transaction that adds the location."""
    await lock_business(db, business_id)
    limit = entitlement.plan.locations_limit
    existing = (await db.execute(select(Location.id).where(Location.business_id == business_id).limit(limit))).all()
    if len(existing) >= limit:
        raise coded_error(
            403, "LOCATION_LIMIT_REACHED",
            f"The {entitlement.plan.name} plan covers {_locations(entitlement.plan)}. Choose a larger plan to add more.",
        )


def month_start(now: datetime) -> datetime:
    return now.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _this_month() -> date:
    return month_start(now_utc()).date()


async def reviews_used(db: AsyncSession, business_id: int) -> int:
    """Reviews that the customer added in this calendar month (UTC). Reviews from Google are not
    counted: whether that is allowed is not established. See app/core/google_review_sync.py."""
    return await db.scalar(select(MonthlyUsage.reviews).where(
        MonthlyUsage.business_id == business_id, MonthlyUsage.month == _this_month())) or 0


async def require_room_for_review(db: AsyncSession, entitlement: Entitlement, business_id: int) -> None:
    plan = entitlement.plan
    if await reviews_used(db, business_id) >= plan.reviews_limit:
        raise coded_error(
            403, "REVIEW_LIMIT_REACHED",
            f"The {plan.name} plan covers {plan.reviews_limit:,} reviews per month, and they are used up. "
            "Choose a larger plan, or continue next month.",
        )


async def count_reviews(db: AsyncSession, business_id: int, count: int) -> None:
    """Add to the usage of this month. Needs lock_business. It is a counter of its own because
    deleting a location also deletes its reviews, which must not give the allowance back."""
    if not count:
        return
    usage = await db.get(MonthlyUsage, (business_id, _this_month()), populate_existing=True)
    if usage is None:
        db.add(MonthlyUsage(business_id=business_id, month=_this_month(), reviews=count))
    else:
        usage.reviews += count

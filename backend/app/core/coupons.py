"""Coupons: what they are worth, who may use them, and how they are described. The text that
customers read is made from the same rules that the checkout applies."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import coded_error
from app.core.plans import price_paise, rupees
from app.models.admin import Coupon, Plan
from app.models.billing import INVOICE_CREATED, INVOICE_FAILED, INVOICE_PENDING, INVOICE_REVIEW, Invoice
from app.models.user import User

#: An open checkout keeps its coupon this long, so that two people cannot both get the last one.
RESERVED_FOR = timedelta(minutes=30)
#: The last day of a coupon ends when it ends in India, where the prices are charged.
INDIA = timezone(timedelta(hours=5, minutes=30))
MIN_PAYMENT_PAISE = 100  # Razorpay takes no smaller payment
#: Coupons of the past. They stay stored, cannot be used, deleted or created again.
RETIRED = frozenset({"FOUNDER100", "SCALEFAST", "ANNUAL20"})


@dataclass(frozen=True)
class Quote:
    base_paise: int
    discount_paise: int

    @property
    def total_paise(self) -> int:
        return self.base_paise - self.discount_paise


def not_usable(detail: str) -> HTTPException:
    return coded_error(400, "COUPON_INVALID", detail)


def quote(plan: Plan, billing_cycle: str, coupon: Optional[Coupon]) -> Quote:
    base = price_paise(plan, billing_cycle)
    if coupon is None:
        return Quote(base, 0)
    if coupon.discount_type == "fixed":
        discount = (coupon.discount_amount_inr or 0) * 100
    else:
        discount = (base * coupon.discount_percent + 50) // 100
    if discount <= 0 or base - discount < MIN_PAYMENT_PAISE:
        # Also a discount larger than the price: it would not be the advertised amount.
        raise not_usable("This coupon cannot be used for this plan.")
    return Quote(base, discount)


def describe(coupon: Coupon, plan_names: Dict[str, str]) -> str:
    fixed = coupon.discount_type == "fixed"
    parts = [f"{rupees((coupon.discount_amount_inr or 0) * 100) if fixed else f'{coupon.discount_percent}%'} off"]
    if coupon.plan_slugs:
        parts.append(" or ".join(plan_names.get(slug, slug) for slug in coupon.plan_slugs) + " plan")
    # Never for a year, whatever was stored: see require_usable.
    parts.append("annual billing (not usable)" if coupon.billing_cycles == ["annual"] else "monthly billing")
    if coupon.first_purchase_only:
        parts.append("first purchase only")
    if coupon.valid_until:
        parts.append(f"until {coupon.valid_until.day} {coupon.valid_until:%b %Y}")
    return ", ".join(parts)


def is_expired(coupon: Coupon, now: datetime) -> bool:
    return coupon.valid_until is not None and now.astimezone(INDIA).date() > coupon.valid_until


async def _find(db: AsyncSession, code: str, lock: bool = False) -> Optional[Coupon]:
    stmt = select(Coupon).where(Coupon.code == code.strip().upper())
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return (await db.execute(stmt)).scalar_one_or_none()


# --- Who may use one ------------------------------------------------------------

#: Refunded payments count too: a refund does not give the coupon back.
_PAID = and_(Invoice.verified_at.is_not(None), Invoice.status != INVOICE_REVIEW)


def _held(now: datetime):
    """An open checkout. Also after a failed attempt: it can be paid with the next one."""
    return and_(
        Invoice.verified_at.is_(None),
        Invoice.created_at > now - RESERVED_FOR,
        or_(
            Invoice.status.in_([INVOICE_CREATED, INVOICE_PENDING]),
            and_(Invoice.status == INVOICE_FAILED, Invoice.razorpay_order_id.is_not(None)),
        ),
    )


async def _count(db: AsyncSession, *conditions) -> int:
    return await db.scalar(
        select(func.count()).select_from(Invoice).join(User, User.id == Invoice.user_id).where(*conditions)
    ) or 0


async def _usage_problem(
    db: AsyncSession, coupon: Coupon, user_id: int, now: datetime, invoice_id: int = 0, count_held: bool = True
) -> Optional[str]:
    others = (Invoice.id != invoice_id, Invoice.coupon_applied == coupon.code)
    phone = await db.scalar(select(User.phone).where(User.id == user_id))
    # A second account with the same phone number is the same customer.
    same_person = or_(User.id == user_id, User.phone == phone) if phone else User.id == user_id

    if coupon.max_uses is not None:
        used = await _count(db, *others, _PAID)
        if count_held:
            used += await _count(db, *others, _held(now), Invoice.user_id != user_id)
        if used >= coupon.max_uses:
            return "This coupon has been used up."
    if coupon.max_uses_per_user is not None:
        if await _count(db, *others, _PAID, same_person) >= coupon.max_uses_per_user:
            return "You have already used this coupon."
    if coupon.first_purchase_only and await _count(db, Invoice.id != invoice_id, _PAID, same_person):
        return "This coupon is only for a first purchase."
    return None


async def require_usable(
    db: AsyncSession, code: str, user_id: int, plan: Plan, billing_cycle: str, now: datetime, lock: bool = False
) -> Coupon:
    """The coupon, or the reason why this customer cannot use it for this purchase. With `lock`
    the answer holds until the end of the transaction that stores the checkout."""
    if billing_cycle == "annual":
        raise not_usable("Annual billing already includes a discount. Coupons cannot be added.")
    coupon = await _find(db, code, lock)
    if coupon is None or not coupon.is_active or coupon.code in RETIRED:
        raise not_usable("This coupon is not valid.")
    if is_expired(coupon, now):
        raise not_usable("This coupon has expired.")
    if coupon.plan_slugs and plan.slug not in coupon.plan_slugs:
        raise not_usable("This coupon is not for this plan.")
    if coupon.billing_cycles and billing_cycle not in coupon.billing_cycles:
        raise not_usable(f"This coupon is only for {' or '.join(coupon.billing_cycles)} billing.")
    problem = await _usage_problem(db, coupon, user_id, now)
    if problem:
        raise not_usable(problem)
    quote(plan, billing_cycle, coupon)
    return coupon


async def problem_when_paid(db: AsyncSession, invoice: Invoice, paid_at: datetime) -> Optional[str]:
    """A checkout can be paid long after it was opened, and several can be open at once, so its
    coupon is checked again. The terms count as they were while the checkout held the coupon."""
    coupon = await _find(db, invoice.coupon_applied, lock=True)
    in_time = paid_at <= invoice.created_at + RESERVED_FOR
    if not in_time and (
        coupon is None or not coupon.is_active or is_expired(coupon, paid_at) or invoice.billing_cycle == "annual"
    ):
        return "The coupon was no longer valid when the payment was made."
    if coupon is None:
        return None
    return await _usage_problem(db, coupon, invoice.user_id, paid_at, invoice.id, count_held=not in_time)

"""What an upgrade costs. The unused part of what was really paid for smaller plans is taken off
the price; if it is worth more than the price, the rest becomes extra time on the new plan. No
money is ever paid back here.

The order records which payment gave which credit (UpgradeCredit). When the upgrade is paid, those
payments end and their credit is marked as used. The database accepts one use per payment.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.coupons import MIN_PAYMENT_PAISE, RESERVED_FOR
from app.core.plans import PERIOD_SECONDS
from app.core.subscription import now_utc, rank_of
from app.models.admin import Plan
from app.models.billing import Invoice, UpgradeCredit


@dataclass(frozen=True)
class Unused:
    source: Invoice
    amount_paise: int
    value_paise: int
    remaining_seconds: int
    total_seconds: int


@dataclass(frozen=True)
class Charge:
    amount_paise: int  # To pay now
    credit_paise: int
    extra_seconds: int


def value_of(payment: Invoice) -> int:
    """Money that was paid for this period and not returned, including what it took over from
    earlier payments when it was an upgrade itself."""
    paid = max((payment.amount_paid_paise or 0) - (payment.amount_refunded_paise or 0), 0)
    return paid + (payment.credit_paise or 0)


def unused(payments: Iterable[Invoice], plans: Dict[str, Plan], plan: Plan, now: datetime) -> List[Unused]:
    """The running and waiting periods of smaller plans. Disputed ones give no credit: they stay as
    they are and go on after the new plan. Counted by started hours, so that the
    price does not change while the customer is reading it."""
    hour, found = now.replace(minute=0, second=0, microsecond=0), []
    for p in sorted(payments, key=lambda p: p.id):
        if not p.entitles or p.disputed_since is not None or p.period_end is None or p.period_end <= now or rank_of(plans.get(p.plan_slug)) >= rank_of(plan):
            continue
        total = PERIOD_SECONDS[p.billing_cycle] + (p.extra_seconds or 0)
        remaining = min(int((p.period_end - max(hour, p.period_start)).total_seconds()), total)
        value = value_of(p)
        found.append(Unused(p, value * remaining // total, value, remaining, total))
    return found


def extra_seconds(base_paise: int, billing_cycle: str, surplus_paise: int) -> int:
    """How long the surplus lasts at the normal price of the new plan."""
    return max(surplus_paise, 0) * PERIOD_SECONDS[billing_cycle] // base_paise if base_paise else 0


def charge(base_paise: int, discount_paise: int, billing_cycle: str, credit_paise: int) -> Charge:
    due = base_paise - discount_paise
    amount = max(due - credit_paise, 0)
    if 0 < amount < MIN_PAYMENT_PAISE:
        amount = MIN_PAYMENT_PAISE  # Razorpay takes no less. The difference becomes time.
    return Charge(amount, credit_paise, extra_seconds(base_paise, billing_cycle, credit_paise + amount - due))


def plan_credits(db: AsyncSession, invoice: Invoice, credits: List[Unused], now: datetime) -> None:
    db.add_all(
        UpgradeCredit(
            invoice_id=invoice.id, source_invoice_id=c.source.id, amount_paise=c.amount_paise, value_paise=c.value_paise,
            remaining_seconds=c.remaining_seconds, total_seconds=c.total_seconds, calculated_at=now,
        )
        for c in credits
    )


async def _planned(db: AsyncSession, invoice: Invoice) -> List[UpgradeCredit]:
    return list((await db.execute(select(UpgradeCredit).where(
        UpgradeCredit.invoice_id == invoice.id, UpgradeCredit.applied_at.is_(None)))).scalars())


async def problem_when_paid(
    db: AsyncSession, invoice: Invoice, payments: List[Invoice], paid_at: datetime
) -> Optional[str]:
    """The amount of the order counts on these credits. They may be gone when it is paid."""
    planned = await _planned(db, invoice)
    if not planned:
        return None
    if paid_at > invoice.created_at + RESERVED_FOR:
        return "The credit for unused days was no longer up to date when the payment was made."
    by_id = {p.id: p for p in payments}
    for c in planned:
        source = by_id.get(c.source_invoice_id)
        if source is None or not source.entitles or source.disputed_since is not None or value_of(source) < c.value_paise:
            return "The credit for unused days was used, refunded or disputed in the meantime."
    return None


async def use_credits(
    db: AsyncSession, invoice: Invoice, payments: List[Invoice], plans: Dict[str, Plan], as_planned: bool
) -> List[UpgradeCredit]:
    """End the smaller plans and give their credit to this invoice. Needs the customer's lock.
    Whatever the amount of the order did not count on becomes extra time."""
    plan, used, now = plans.get(invoice.plan_slug), [], now_utc()
    if plan is None:
        return used
    by_id = {p.id: p for p in payments}
    if as_planned:
        used = await _planned(db, invoice)
    known = {c.source_invoice_id for c in used}
    fresh = [u for u in unused([p for p in payments if p.id != invoice.id], plans, plan, now) if u.source.id not in known]
    for u in fresh:
        used.append(UpgradeCredit(
            invoice_id=invoice.id, source_invoice_id=u.source.id, amount_paise=u.amount_paise, value_paise=u.value_paise,
            remaining_seconds=u.remaining_seconds, total_seconds=u.total_seconds, calculated_at=now))
    for c in used:
        c.applied_at = now
        source = by_id[c.source_invoice_id]
        source.ended_at, source.end_reason = now, "upgraded"
    db.add_all(used)
    invoice.credit_paise = sum(c.amount_paise for c in used)
    if used:
        due = (invoice.base_paise or 0) - round(invoice.discount_amount * 100)
        surplus = invoice.credit_paise + (invoice.amount_paise or 0) - due
        invoice.extra_seconds = extra_seconds(invoice.base_paise or 0, invoice.billing_cycle, surplus)
    else:
        invoice.extra_seconds = 0
    await db.flush()
    return used

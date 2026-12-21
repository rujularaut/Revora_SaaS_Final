"""Turns what Razorpay says about a payment into the state of an invoice and of the plan.

Only Razorpay's own word counts: a signed webhook, or the answer to our request. The browser
can tell us where to look, never that something was paid. Events arrive more than once, at the
same time and in any order, so each step here can be repeated and never goes backwards.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import coupons, credits
from app.core.plans import plans_by_slug
from app.core.razorpay_client import fetch_order_payments
from app.core.subscription import current_payment, now_utc, pause_start, schedule
from app.models.billing import (
    DISPUTE_HOLDS, INVOICE_CREATED, INVOICE_FAILED, INVOICE_PAID, INVOICE_PENDING, INVOICE_REFUNDED, INVOICE_REVIEW,
    BillingDispute, BillingHistory, Invoice, PaymentEvent, UpgradeCredit,
)
from app.models.user import User

logger = logging.getLogger(__name__)

UNPAID = (INVOICE_CREATED, INVOICE_PENDING, INVOICE_FAILED)
PAYMENT_EVENTS = {"payment.authorized", "payment.captured", "payment.failed", "order.paid"}


async def lock_customer(db: AsyncSession, user_id: int) -> None:
    """Every change of payments begins here. A pause that began by itself, because a disputed
    period came up, is stored first: the change may hide when that was."""
    await db.execute(select(User.id).where(User.id == user_id).with_for_update(key_share=True))
    await _store_pause(db, await _customer(db, user_id), await customer_payments(db, user_id))


async def lock_invoice(db: AsyncSession, *conditions) -> Optional[Invoice]:
    """The customer is locked first: all their payments together decide about their periods."""
    user_id = await db.scalar(select(Invoice.user_id).where(*conditions))
    if user_id is None:
        return None
    await lock_customer(db, user_id)
    return (await db.execute(
        select(Invoice).where(*conditions).with_for_update().execution_options(populate_existing=True)
    )).scalar_one_or_none()


def remember(db: AsyncSession, invoice: Invoice, event: str, **details: Any) -> None:
    """An entry in the history, in the same transaction as the change. Numbers and ids only."""
    db.add(BillingHistory(
        user_id=invoice.user_id, invoice_id=invoice.id, occurred_at=now_utc(), event=event, details=details))


async def customer_payments(db: AsyncSession, user_id: int) -> List[Invoice]:
    """Needs the customer's lock."""
    await db.flush()
    return list((await db.execute(
        select(Invoice).where(Invoice.user_id == user_id, Invoice.verified_at.is_not(None)).order_by(Invoice.id)
        .execution_options(populate_existing=True)
    )).scalars())


async def _customer(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    await db.refresh(user, ["billing_held_since"])  # Only this: requests hold the loaded user too
    return user


async def is_paused(db: AsyncSession, user_id: int) -> bool:
    """Needs the customer's lock."""
    return await db.scalar(select(User.billing_held_since).where(User.id == user_id)) is not None


async def _store_pause(db: AsyncSession, user: User, payments: List[Invoice]) -> None:
    if user.billing_held_since is not None:
        return
    plans = await plans_by_slug(db)
    since = pause_start(payments, plans, now_utc())
    if since is not None:
        user.billing_held_since = since
        remember(db, current_payment(payments, plans, since), "paused", since=since.isoformat())
        await db.flush()


async def update_periods(db: AsyncSession, invoice: Invoice) -> None:
    """Bring the customer's paid periods in line with their payments and disputes. Needs the
    customer's lock. Repeating it changes nothing.

    1. Refunded and lost payments end, and so does an upgrade that was paid with their credit.
    2. A dispute without an outcome marks its payment, and the upgrades that its credit paid for.
    3. While the plan runs on a marked payment, everything that was paid stands still. Afterwards
       it goes on where it stopped, so the customer gets back exactly the time that was taken away.
       Disputes about anything else, such as a period that is over, pause nothing.
    4. Waiting periods move forward or back.
    """
    payments, now, plans = await customer_payments(db, invoice.user_id), now_utc(), await plans_by_slug(db)
    user = await _customer(db, invoice.user_id)

    ended = {p.id: "refunded" for p in payments if p.status == INVOICE_REFUNDED}
    ended.update({p.id: "dispute_lost" for p in payments if p.dispute_status == "lost"})
    disputed = set((await db.execute(select(BillingDispute.invoice_id).where(
        BillingDispute.invoice_id.in_([p.id for p in payments]), BillingDispute.status.in_(DISPUTE_HOLDS)))).scalars())
    used = (await db.execute(
        select(UpgradeCredit.source_invoice_id, UpgradeCredit.invoice_id)
        .where(UpgradeCredit.applied_at.is_not(None), UpgradeCredit.source_invoice_id.in_([p.id for p in payments]))
        .order_by(UpgradeCredit.id)
    )).all()
    for source_id, target_id in used:  # An upgrade of an upgrade comes later in this list
        if source_id in ended:
            ended.setdefault(target_id, "credit_returned")
        if source_id in disputed:
            disputed.add(target_id)
    for p in payments:
        if p.id in ended and p.ended_at is None:
            p.ended_at, p.end_reason = now, ended[p.id]
            remember(db, p, "ended", reason=p.end_reason)
        p.disputed_since = (p.disputed_since or now) if p.id in disputed else None

    since = user.billing_held_since
    if since is not None:
        # What the plan stood still on may have been settled, or something else may be behind it.
        current = current_payment(payments, plans, since)
        if current is None or current.disputed_since is None:
            for p in payments:
                if p.entitles and p.period_end is not None and p.period_end > since:
                    p.period_end += now - since
                    if p.period_start > since:
                        p.period_start += now - since
            user.billing_held_since = None
            remember(db, invoice, "resumed", microseconds=(now - since) // timedelta(microseconds=1))

    schedule(payments, plans, user.billing_held_since or now)
    await db.flush()
    await _store_pause(db, user, payments)


async def start_plan(db: AsyncSession, invoice: Invoice, as_planned: bool) -> None:
    """The invoice is paid. `as_planned`: its amount counted on the credits recorded with it."""
    invoice.status = INVOICE_PAID
    payments = await customer_payments(db, invoice.user_id)
    used = []
    if invoice.dispute_status != "lost":  # Otherwise the money is gone already, and the smaller plan goes on
        used = await credits.use_credits(db, invoice, payments, await plans_by_slug(db), as_planned)
    remember(
        db, invoice, "upgraded" if used else "started", paid_paise=invoice.amount_paid_paise, credit_paise=invoice.credit_paise,
        extra_seconds=invoice.extra_seconds, sources=[c.source_invoice_id for c in used])
    await update_periods(db, invoice)


async def end_plan(db: AsyncSession, invoice: Invoice) -> None:
    """Cancelled by an administrator."""
    invoice.ended_at, invoice.end_reason = now_utc(), "cancelled"
    remember(db, invoice, "ended", reason="cancelled")
    await update_periods(db, invoice)


def paise(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _text(value: Any, length: int) -> Optional[str]:
    return str(value).replace("\x00", "")[:length] if value else None


def _paid_at(payment: Dict[str, Any]) -> datetime:
    try:
        return min(datetime.fromtimestamp(payment["created_at"], timezone.utc), now_utc())
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return now_utc()


def _belongs(invoice: Invoice, payment: Dict[str, Any]) -> bool:
    return bool(payment.get("id")) and payment.get("order_id") == invoice.razorpay_order_id


def _record_payment(invoice: Invoice, payment: Dict[str, Any]) -> None:
    invoice.razorpay_payment_id = _text(payment["id"], 100)
    invoice.razorpay_method = _text(payment.get("method"), 50) or "Razorpay"
    invoice.amount_paid_paise = paise(payment.get("amount"))
    invoice.verified_at, invoice.paid_at = now_utc(), _paid_at(payment)
    invoice.error_code = invoice.error_description = None


async def apply_payment(db: AsyncSession, invoice: Invoice, payment: Dict[str, Any]) -> str:
    """`payment` is Razorpay's payment entity. Returns what happened, for the record."""
    if not _belongs(invoice, payment):
        return "wrong_order"
    status, same = payment.get("status"), invoice.razorpay_payment_id == payment["id"]

    if status == "captured":
        if invoice.verified_at is not None:
            if same:
                return "already_applied"
            logger.error("Invoice %s was paid a second time. Refund one of the payments at Razorpay.", invoice.id)
            invoice.error_code, invoice.error_description = "SECOND_PAYMENT", "This order was paid twice."
            return "second_payment"
        _record_payment(invoice, payment)
        problem = None
        if payment.get("currency") != invoice.currency or invoice.amount_paid_paise < (invoice.amount_paise or 0):
            invoice.error_code, problem = "AMOUNT_MISMATCH", "The amount paid is not the amount of the order."
        elif invoice.coupon_applied:
            problem = await coupons.problem_when_paid(db, invoice, invoice.paid_at)
            invoice.error_code = "COUPON_NOT_VALID" if problem else None
        if not problem and await is_paused(db, invoice.user_id):
            invoice.error_code, problem = "DISPUTE_OPEN", "It was paid while the plan was paused by a dispute."
        if not problem:
            problem = await credits.problem_when_paid(
                db, invoice, await customer_payments(db, invoice.user_id), invoice.paid_at)
            invoice.error_code = "CREDIT_NOT_VALID" if problem else None
        if problem:
            # The money is there, but not for what was ordered: a person has to decide.
            logger.error("The payment of invoice %s needs a decision: %s", invoice.id, invoice.error_code)
            invoice.status, invoice.error_description = INVOICE_REVIEW, problem
            return "needs_review"
        await start_plan(db, invoice, as_planned=True)
        return "paid"

    if invoice.status not in UNPAID or (invoice.status == INVOICE_PENDING and not same):
        return "already_applied"
    if status == "authorized":
        invoice.status, invoice.razorpay_payment_id = INVOICE_PENDING, _text(payment["id"], 100)
        invoice.error_code = invoice.error_description = None
        return "pending"
    if status == "failed":
        # Not the end: the same order can still be paid with another attempt.
        invoice.status = INVOICE_FAILED
        invoice.error_code = _text(payment.get("error_code"), 100) or "PAYMENT_FAILED"
        invoice.error_description = _text(payment.get("error_description"), 500)
        return "failed"
    return "ignored"


async def apply_refund(db: AsyncSession, invoice: Invoice, payment: Dict[str, Any]) -> str:
    """`payment` states the total refunded so far, so repeated and reordered events are harmless."""
    refunded, paid = paise(payment.get("amount_refunded")), paise(payment.get("amount"))
    if refunded <= 0 or not _belongs(invoice, payment):
        return "ignored"
    if invoice.verified_at is None:
        if payment.get("captured") is False:
            # Authorised, never captured, and returned by Razorpay: nothing was ever paid.
            if invoice.status == INVOICE_PENDING and invoice.razorpay_payment_id != payment["id"]:
                return "ignored"
            invoice.status = INVOICE_FAILED
            invoice.error_code, invoice.error_description = "PAYMENT_RETURNED", "The payment was returned by Razorpay."
            return "returned"
        if refunded < paid:
            # This event overtook the one about the payment itself.
            await apply_payment(db, invoice, {**payment, "status": "captured"})
        else:
            _record_payment(invoice, payment)
    if invoice.razorpay_payment_id != payment["id"]:
        logger.warning("A second payment of invoice %s was refunded.", invoice.id)
        if invoice.error_code == "SECOND_PAYMENT":
            invoice.error_code = invoice.error_description = None
        return "second_payment_refunded"
    if refunded <= (invoice.amount_refunded_paise or 0):
        return "already_applied"
    invoice.amount_refunded_paise = refunded
    if invoice.amount_refunded_paise < (invoice.amount_paid_paise or paid):
        remember(db, invoice, "partly_refunded", refunded_paise=invoice.amount_refunded_paise)
        return "partly_refunded"
    if invoice.status == INVOICE_REFUNDED:
        return "already_applied"
    invoice.status = INVOICE_REFUNDED
    await update_periods(db, invoice)
    return "refunded"


async def _apply_event(db: AsyncSession, event: str, entities: Dict[str, Dict[str, Any]]) -> str:
    if not (event in PAYMENT_EVENTS or event == "refund.processed" or event.startswith("payment.dispute.")):
        return "ignored"
    payment, dispute = entities.get("payment", {}), entities.get("dispute", {})
    known = [
        column == value for column, value in (
            (Invoice.razorpay_order_id, payment.get("order_id")),
            (Invoice.razorpay_payment_id, payment.get("id") or dispute.get("payment_id")),
        )
        if isinstance(value, str) and value
    ]
    invoice = await lock_invoice(db, or_(*known)) if known else None
    if invoice is None:
        logger.warning("Razorpay sent %s for a payment that is not in this database.", event)
        return "unknown_payment"
    if event == "refund.processed":
        return await apply_refund(db, invoice, payment)
    if event.startswith("payment.dispute."):
        from app.core.disputes import apply_dispute  # It builds on this module
        return await apply_dispute(db, invoice, {"payment_id": payment.get("id"), **dispute}, event)
    return await apply_payment(db, invoice, payment)


async def handle_event(db: AsyncSession, event_id: str, body: Dict[str, Any]) -> str:
    """Apply one webhook whose signature was checked. The caller commits: the event is recorded
    together with its effect, so a failed one is delivered and applied again."""
    event = _text(body.get("event"), 60) or "unknown"
    payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
    entities = {
        name: part["entity"] for name, part in payload.items()
        if isinstance(part, dict) and isinstance(part.get("entity"), dict)
    }
    # A second delivery at the same moment waits here until the first one is done.
    first = await db.execute(
        insert(PaymentEvent).values(event_id=event_id, event=event, outcome="", received_at=now_utc())
        .on_conflict_do_nothing().returning(PaymentEvent.event_id)
    )
    if first.first() is None:
        return "duplicate"
    outcome = await _apply_event(db, event, entities)
    record = await db.get(PaymentEvent, event_id)
    record.outcome = outcome
    record.payment_id = _text(entities.get("payment", {}).get("id"), 100)
    return outcome


async def ask_razorpay(db: AsyncSession, invoice: Invoice) -> str:
    """Compare an invoice with Razorpay: for a webhook that never came, or a closed browser."""
    invoice_id, order_id = invoice.id, invoice.razorpay_order_id
    await db.commit()  # Hold no transaction while Razorpay answers
    payments = await asyncio.to_thread(fetch_order_payments, order_id)
    invoice = await lock_invoice(db, Invoice.id == invoice_id)
    order = {"captured": 0, "refunded": 0, "authorized": 1, "failed": 2}
    known = sorted((p for p in payments if p.get("status") in order), key=lambda p: order[p["status"]])
    outcome = "no_payment"
    if known:
        refunded = paise(known[0].get("amount_refunded")) > 0
        outcome = await (apply_refund if refunded else apply_payment)(db, invoice, known[0])
    await db.commit()
    return outcome

"""Disputes about payments. While one is open about the money that the running plan was paid with,
directly or through the credit of an upgrade, the plan and its time pause. Disputes about anything
else pause nothing. app/core/payments.py:update_periods decides it.

Razorpay's "closed" says neither won nor lost. It never gives access back by itself: we ask
Razorpay, and if that does not settle it, an administrator decides.
"""
import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import payments
from app.core.database import AsyncSessionLocal
from app.core.razorpay_client import fetch_payment_and_dispute
from app.core.subscription import now_utc
from app.models.billing import DISPUTE_HOLDS, BillingDispute, Invoice

logger = logging.getLogger(__name__)

#: A status only ever gives way to a higher one, so late and repeated events change nothing.
RANK = {"open": 0, "under_review": 0, "action_required": 0, "closed": 1, "won": 2, "lost": 3,
        "closed_restored": 4, "closed_ended": 4}
FROM_RAZORPAY = {"open", "under_review", "action_required", "closed", "won", "lost"}


async def _summarize(db: AsyncSession, invoice: Invoice) -> None:
    """The invoice shows the dispute that decides about it."""
    await db.flush()
    rows = list((await db.execute(
        select(BillingDispute).where(BillingDispute.invoice_id == invoice.id).order_by(BillingDispute.updated_at)
    )).scalars())
    lost = [r for r in rows if r.status in ("lost", "closed_ended")]
    holding = sorted((r for r in rows if r.status in DISPUTE_HOLDS), key=lambda r: r.status != "closed")
    decisive = (lost or holding or rows)[-1]
    invoice.dispute_id = decisive.dispute_id
    invoice.dispute_status = {"closed_ended": "lost", "closed_restored": "won"}.get(decisive.status, decisive.status)


async def apply_dispute(db: AsyncSession, invoice: Invoice, dispute: Dict[str, Any], event: str = "") -> str:
    status = str(dispute.get("status") or event.rsplit(".", 1)[-1])
    dispute_id, payment_id = dispute.get("id"), dispute.get("payment_id")
    if status not in FROM_RAZORPAY or not isinstance(dispute_id, str) or not dispute_id:
        return "ignored"
    if invoice.verified_at is not None and payment_id != invoice.razorpay_payment_id:
        logger.error("Another payment of invoice %s is disputed.", invoice.id)
        return "second_payment_disputed"
    row = await db.get(BillingDispute, dispute_id[:100], populate_existing=True)
    if row is None:
        row = BillingDispute(dispute_id=dispute_id[:100], invoice_id=invoice.id, status=status, opened_at=now_utc(), updated_at=now_utc())
        db.add(row)
    elif row.invoice_id != invoice.id or row.status == status or RANK[status] < RANK[row.status] or RANK[row.status] == 4:
        return "already_applied"
    row.status, row.updated_at = status, now_utc()
    payments.remember(db, invoice, f"dispute_{status}", dispute=row.dispute_id)
    await _summarize(db, invoice)
    await payments.update_periods(db, invoice)
    return f"dispute_{status}"


async def resolve(db: AsyncSession, invoice: Invoice, dispute_id: str, restore: bool) -> bool:
    """The decision of an administrator about a closed dispute. False if none is waiting."""
    row = await db.get(BillingDispute, dispute_id, populate_existing=True)
    if row is None or row.invoice_id != invoice.id or row.status != "closed":
        return False
    row.status, row.updated_at = "closed_restored" if restore else "closed_ended", now_utc()
    payments.remember(db, invoice, f"dispute_{row.status}", dispute=row.dispute_id)
    await _summarize(db, invoice)
    await payments.update_periods(db, invoice)
    return True


@dataclass(frozen=True)
class Checked:
    """What Razorpay answered."""
    dispute_status: str
    amount_deducted_paise: Optional[int]
    payment_status: str
    amount_refunded_paise: int
    needs_decision: bool


async def ask_razorpay(db: AsyncSession, invoice_id: int, dispute_id: str) -> Optional[Checked]:
    """Fetch the payment and the dispute, and apply the outcome if there is a clear one. None if
    this dispute is not known. Raises RazorpayError."""
    row = await db.get(BillingDispute, dispute_id)
    invoice = await db.get(Invoice, invoice_id)
    if row is None or invoice is None or row.invoice_id != invoice.id or not invoice.razorpay_payment_id:
        return None
    payment_id = invoice.razorpay_payment_id
    await db.commit()  # Hold no transaction while Razorpay answers
    payment, dispute = await asyncio.to_thread(fetch_payment_and_dispute, payment_id, dispute_id)

    invoice = await payments.lock_invoice(db, Invoice.id == invoice_id)
    refunded = payments.paise(payment.get("amount_refunded"))
    if refunded:
        await payments.apply_refund(db, invoice, payment)
    status = str(dispute.get("status"))
    if status == "won" and refunded:
        status = "closed"  # Won, and yet money went back: a person has to look at it.
    await apply_dispute(db, invoice, {**dispute, "status": status})
    row = await db.get(BillingDispute, dispute_id, populate_existing=True)
    checked = Checked(
        dispute_status=str(dispute.get("status"))[:30],
        amount_deducted_paise=dispute.get("amount_deducted") if isinstance(dispute.get("amount_deducted"), int) else None,
        payment_status=str(payment.get("status"))[:30],
        amount_refunded_paise=refunded,
        needs_decision=row.status == "closed",
    )
    await db.commit()
    return checked


async def check_closed(dispute_id: str) -> None:
    """After the webhook was answered. If this fails, the dispute stays closed, access stays
    paused, and the administrator sees it."""
    try:
        async with AsyncSessionLocal() as db:
            row = await db.get(BillingDispute, dispute_id)
            if row is not None and row.status == "closed":
                await ask_razorpay(db, row.invoice_id, dispute_id)
    except Exception as exc:
        logger.error("A closed dispute could not be checked: %s", type(exc).__name__)

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimeStampedModel

INVOICE_CREATED = "created"  # Order created, nothing paid yet
INVOICE_PENDING = "pending"  # The customer paid, Razorpay has not confirmed it yet
INVOICE_PAID = "Paid"
INVOICE_FAILED = "failed"  # The last attempt failed; the order can still be paid
INVOICE_REVIEW = "review"  # Money arrived, but not as ordered: an administrator decides
INVOICE_REFUNDED = "refunded"  # Completely

#: Disputes without an outcome. "closed" waits for a decision. They pause a plan only while it
#: runs on the disputed money: see Invoice.disputed_since.
DISPUTE_HOLDS = ("open", "under_review", "action_required", "closed")


class Invoice(TimeStampedModel):
    """One checkout: the order, its payment, and the period of the plan that it bought.
    app/core/payments.py is the only place that changes the payment and the period."""
    __tablename__ = "billing_invoices"

    invoice_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, default=lambda: f"REV-{uuid.uuid4().hex[:8].upper()}")
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)

    plan_name: Mapped[str] = mapped_column(String(100), nullable=False)
    plan_slug: Mapped[str] = mapped_column(String(50), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly", nullable=False)

    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    # What the customer has to pay, after the discount.
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    amount_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    coupon_applied: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    discount_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    payment_method: Mapped[str] = mapped_column(String(50), default="Razorpay / Card", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default=INVOICE_CREATED, nullable=False)
    receipt_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    razorpay_order_id: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    razorpay_payment_id: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    razorpay_signature: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    razorpay_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    error_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # When Razorpay confirmed the payment to us. Older versions also stored "Paid" invoices
    # without any payment, so the status alone proves nothing.
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    amount_paid_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    amount_refunded_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dispute_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    dispute_status: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    # Since when a dispute without an outcome is about this payment, or about one whose credit
    # paid for it. Set by app/core/payments.py:update_periods.
    disputed_since: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set by app/core/subscription.py:schedule.
    period_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # The price of the plan before the coupon and the credit.
    base_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # From smaller plans, see app/core/credits.py. What the price did not need became extra time.
    credit_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extra_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # The locations to keep if the plan covers fewer than there are. Fixed once the period begins.
    location_ids: Mapped[Optional[list]] = mapped_column(JSON(none_as_null=True), nullable=True)
    # Ended before its time: upgraded | cancelled | refunded | dispute_lost | credit_returned
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    @property
    def entitles(self) -> bool:
        """This payment gives access during its period."""
        return (
            self.status == INVOICE_PAID and self.verified_at is not None and self.ended_at is None
            and self.dispute_status != "lost"
        )

    @property
    def state(self) -> str:
        """In one word, for every page."""
        if self.status == INVOICE_REFUNDED:
            return "refunded"
        if self.verified_at is not None:
            if self.dispute_status == "lost":
                return "dispute_lost"
            if self.status == INVOICE_REVIEW:
                return "review"
            if self.dispute_status in DISPUTE_HOLDS:
                return "dispute_closed" if self.dispute_status == "closed" else "disputed"
            if self.end_reason in ("upgraded", "cancelled", "credit_returned"):
                return "upgraded" if self.end_reason == "upgraded" else "ended"
            return "partly_refunded" if self.amount_refunded_paise else "paid"
        if (self.status or "").lower() == "paid":
            return "unverified"
        if self.status in (INVOICE_PENDING, INVOICE_FAILED):
            return self.status
        recent = self.created_at > datetime.now(timezone.utc) - timedelta(minutes=30)
        return "open" if recent else "expired"

    @property
    def amount_refunded(self) -> float:
        return (self.amount_refunded_paise or 0) / 100

    @property
    def credit(self) -> float:
        return (self.credit_paise or 0) / 100

    @property
    def has_receipt(self) -> bool:
        return self.verified_at is not None

    @property
    def can_check(self) -> bool:
        """Asking Razorpay could show something new."""
        return self.verified_at is None and self.razorpay_order_id is not None

    @property
    def message(self) -> Optional[str]:
        return self.error_description if self.state in ("failed", "review") else None


class UpgradeCredit(Base):
    """How much of an earlier payment pays for an upgrade. Kept as the record of the calculation."""
    __tablename__ = "upgrade_credits"
    __table_args__ = (
        Index("uq_upgrade_credits_used_once", "source_invoice_id", unique=True, postgresql_where=text("applied_at IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(Integer, ForeignKey("billing_invoices.id", ondelete="CASCADE"), index=True, nullable=False)
    source_invoice_id: Mapped[int] = mapped_column(Integer, ForeignKey("billing_invoices.id", ondelete="CASCADE"), nullable=False)
    # amount = value * remaining / total
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    value_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    total_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class BillingDispute(Base):
    """See app/core/disputes.py. A payment can have several, one after the other or at once."""
    __tablename__ = "billing_disputes"

    dispute_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    invoice_id: Mapped[int] = mapped_column(Integer, ForeignKey("billing_invoices.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BillingHistory(Base):
    """Every change of a plan, with its numbers, written together with the change. Only added to."""
    __tablename__ = "billing_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    invoice_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("billing_invoices.id", ondelete="CASCADE"), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event: Mapped[str] = mapped_column(String(40), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False)


class BillingMigrationChange(Base):
    """Which existing rows migration c4e8b1f6d3a7 changed. Its downgrade reads it; nothing else does."""
    __tablename__ = "billing_migration_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    record_id: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    before: Mapped[str] = mapped_column(String(30), nullable=False)
    after: Mapped[str] = mapped_column(String(30), nullable=False)


class PaymentEvent(Base):
    """One row per webhook of Razorpay, written in the transaction that applies it. A repeated
    delivery finds the row and does nothing. No customer data."""
    __tablename__ = "payment_events"

    event_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    event: Mapped[str] = mapped_column(String(60), nullable=False)
    payment_id: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MonthlyUsage(Base):
    """How many reviews a business added by hand in a calendar month. Only ever counted up, and
    never for reviews from Google."""
    __tablename__ = "monthly_usage"

    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)  # Its first day
    reviews: Mapped[int] = mapped_column(Integer, nullable=False)

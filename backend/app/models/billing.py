import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import TimeStampedModel


class Invoice(TimeStampedModel):
    """
    Billing invoice.

    In Phase 1 this row doubles as the pending Razorpay payment/order record:

    - `status="created"` -> Razorpay order created, payment not verified yet
    - `status="Paid"`    -> payment verified server-side, plan activated
    - `status="failed"`  -> signature/payment verification failed

    The unique indexes on `razorpay_order_id` / `razorpay_payment_id` are NULL-friendly
    (PostgreSQL allows multiple NULLs), so invoices created before the Razorpay
    integration - and any non-gateway invoice - remain valid.
    """
    __tablename__ = "billing_invoices"

    invoice_number: Mapped[str] = mapped_column(String(100), unique=True, index=True, default=lambda: f"REV-{uuid.uuid4().hex[:8].upper()}")
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)

    plan_name: Mapped[str] = mapped_column(String(100), nullable=False)
    plan_slug: Mapped[str] = mapped_column(String(50), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly", nullable=False)
    
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    # Exact gateway amount in the smallest currency unit (paise) - avoids float ambiguity.
    amount_paise: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    coupon_applied: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    discount_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    payment_method: Mapped[str] = mapped_column(String(50), default="Razorpay / Card", nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Paid", nullable=False)
    receipt_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # ---- Razorpay (Phase 1) ----
    razorpay_order_id: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    razorpay_payment_id: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    razorpay_signature: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    razorpay_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    error_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

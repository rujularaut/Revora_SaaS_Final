import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import (
    BigInteger, String, Boolean, CheckConstraint, Date, Identity, Integer, DateTime, JSON, func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    price_inr: Mapped[int] = mapped_column(Integer, nullable=False)
    price_usd: Mapped[int] = mapped_column(Integer, nullable=False)
    locations_limit: Mapped[int] = mapped_column(Integer, default=1)
    reviews_limit: Mapped[int] = mapped_column(Integer, default=500)
    features: Mapped[list] = mapped_column(JSON, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Coupon(Base):
    """A discount at the checkout. app/core/coupons.py applies every rule, and describes the
    coupon to customers from the same rules."""
    __tablename__ = "coupons"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    discount_type: Mapped[str] = mapped_column(String(10), default="percent", nullable=False)  # or "fixed"
    discount_percent: Mapped[int] = mapped_column(Integer, default=0)
    discount_amount_inr: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # None means no such restriction.
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # The last day
    max_uses: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_uses_per_user: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    plan_slugs: Mapped[Optional[list]] = mapped_column(JSON(none_as_null=True), nullable=True)
    billing_cycles: Mapped[Optional[list]] = mapped_column(JSON(none_as_null=True), nullable=True)
    first_purchase_only: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # A note for administrators. Customers never see it: nothing checks that it is true.
    discount_text: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    # Written by older versions and no longer used.
    valid_till: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    uses_count: Mapped[int] = mapped_column(Integer, default=0)


class AdminAuditEvent(Base):
    """One thing an administrator did, or that was refused. Written by app/core/audit.py only;
    a database trigger refuses to change or delete rows. No foreign key, so that an entry
    outlives the account it is about."""
    __tablename__ = "admin_audit_events"
    __table_args__ = (
        CheckConstraint("outcome IN ('success', 'unchanged', 'refused', 'failed')", name="ck_admin_audit_outcome"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    actor_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # None: not signed in
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    target_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    target_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)

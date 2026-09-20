"""
Revora SaaS — Subscription Models (Engineer 2).

SQLAlchemy 2.0 Mapped models for the billing/monetisation domain:
  - Plan   : subscription tiers (Starter, Growth, Pro)
  - Coupon : discount codes for promotional campaigns
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Plan(Base):
    """
    A subscription plan that business owners purchase.

    Prices are stored in **paise** (1 INR = 100 paise) to avoid
    floating-point rounding issues.

    Example:
        Starter → price_inr = 29_900  (₹299.00)
        Growth  → price_inr = 59_900  (₹599.00)
        Pro     → price_inr = 99_900  (₹999.00)
    """

    __tablename__ = "plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    price_inr: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="Price in paise (1 INR = 100 paise)"
    )
    review_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="Max AI-generated review replies per month"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<Plan id={self.id} name={self.name!r} ₹{self.price_inr / 100:.0f}>"


class Coupon(Base):
    """
    A promotional discount coupon.

    Codes are stored uppercase. Validation checks:
      - ``is_active`` is True
      - ``current_uses < max_uses``
      - ``valid_until`` is None or in the future
    """

    __tablename__ = "coupons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(
        String(50), unique=True, nullable=False, index=True
    )
    discount_percentage: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="Discount 1–100 %"
    )
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False)
    current_uses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<Coupon id={self.id} code={self.code!r} {self.discount_percentage}% off>"

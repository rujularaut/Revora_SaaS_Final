import enum
import secrets
from typing import Optional, List, TYPE_CHECKING
from datetime import datetime
from sqlalchemy import String, Boolean, Enum as SQLEnum, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business


def new_session_key() -> str:
    return secrets.token_hex(16)


class UserRole(str, enum.Enum):
    USER = "user"
    ADMIN = "admin"


class User(TimeStampedModel):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(100), default="India", nullable=True)
    role: Mapped[UserRole] = mapped_column(
        SQLEnum(UserRole, name="user_role_enum", native_enum=False),
        default=UserRole.USER,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Part of every session token. Replacing it signs the user out everywhere.
    session_key: Mapped[str] = mapped_column(String(64), default=new_session_key, nullable=False)

    # The trial. A second account of the same person gets the end of the first: app/core/trials.py.
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Since when a dispute about the running plan pauses it and its time: app/core/payments.py. A
    # pause that begins with a later period is only stored with the next change; ask
    # app/core/subscription.py:paused_since.
    billing_held_since: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Written by older versions. Only read for plans that were activated without a payment; what a
    # customer may use is decided in app/core/subscription.py.
    current_plan_slug: Mapped[Optional[str]] = mapped_column(String(50), default="starter", nullable=True)
    billing_cycle: Mapped[Optional[str]] = mapped_column(String(20), default="monthly", nullable=True)
    subscription_status: Mapped[Optional[str]] = mapped_column(String(50), default="trial", nullable=True)
    subscription_renews_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    businesses: Mapped[List["Business"]] = relationship("Business", back_populates="user", cascade="all, delete-orphan", order_by="Business.id")

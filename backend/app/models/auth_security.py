"""Server-side state for phone verification and rate limiting."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimeStampedModel


class PhoneVerification(TimeStampedModel):
    """Latest OTP per phone. Only keyed hashes of the code and proof are stored."""
    __tablename__ = "phone_verifications"

    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    code_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Set once the code was entered correctly; signup must present the matching token.
    proof_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class TrialClaim(Base):
    """When the first trial of a phone number or email address ends. See app/core/trials.py."""
    __tablename__ = "trial_claims"

    identifier: Mapped[str] = mapped_column(String(64), primary_key=True)
    trial_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RevokedSession(Base):
    """A session that was signed out before it expired. Kept until it would have expired."""
    __tablename__ = "revoked_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)  # The token's "jti"
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class RateLimitCounter(Base):
    """Fixed-window counter shared by all workers. Keys are hashed (no PII)."""
    __tablename__ = "rate_limit_counters"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)

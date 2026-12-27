"""Google Business Profile connection, linked locations and pending OAuth attempts."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import TimeStampedModel

#: A review synchronization without an end after this time died with its process.
REVIEWS_SYNC_ABANDONED_AFTER = timedelta(minutes=15)


class GoogleConnection(TimeStampedModel):
    """One Google account per business. Tokens are only ever stored encrypted."""
    __tablename__ = "google_connections"

    business_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    google_subject: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    google_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    refresh_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    access_token_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Expected, not guaranteed: Google may revoke earlier. Null means no known limit.
    refresh_token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[str] = mapped_column(Text, nullable=False)
    # "connected" or "needs_reconnect"
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    status_reason: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class GoogleLocationLink(TimeStampedModel):
    """Maps a TickReply location to a Google Business Profile location."""
    __tablename__ = "google_location_links"
    __table_args__ = (
        UniqueConstraint("business_id", "google_location_name", name="uq_google_link_business_location"),
        # Only a location of the same business.
        ForeignKeyConstraint(
            ["location_id", "business_id"], ["locations.id", "locations.business_id"],
            name="fk_google_location_links_location_business", ondelete="CASCADE",
        ),
        CheckConstraint(
            "(reviews_sync_finished_at IS NULL OR reviews_sync_started_at IS NOT NULL) "
            "AND (reviews_sync_error IS NULL OR reviews_sync_finished_at IS NOT NULL)",
            name="ck_google_link_reviews_sync",
        ),
    )

    business_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    connection_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("google_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    location_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    google_account_name: Mapped[str] = mapped_column(String(100), nullable=False)
    google_location_name: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)

    # The latest review synchronization; it is running while only "started" is set.
    reviews_sync_started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reviews_sync_finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reviews_sync_error: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # GoogleError.code
    # The last one that completed, even if a later one failed.
    reviews_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def reviews_sync_state(self) -> str:
        """The latest synchronization: never | running | succeeded | partial | failed."""
        if self.reviews_sync_started_at is None:
            return "never"
        if self.reviews_sync_finished_at is None:
            running = datetime.now(timezone.utc) - self.reviews_sync_started_at < REVIEWS_SYNC_ABANDONED_AFTER
            return "running" if running else "failed"
        if self.reviews_sync_error == "REVIEW_LIMIT_REACHED":
            return "partial"
        return "failed" if self.reviews_sync_error else "succeeded"


class GoogleOAuthState(TimeStampedModel):
    """A started, not yet completed OAuth attempt. Single use and short lived."""
    __tablename__ = "google_oauth_states"

    state_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    business_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    code_verifier_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

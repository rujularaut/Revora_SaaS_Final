from datetime import date, datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import (
    CheckConstraint, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, String, Text,
    UniqueConstraint, and_, case, func, not_, or_,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business
    from app.models.location import Location
    from app.models.whatsapp_alert import WhatsAppReviewAlert


class Review(TimeStampedModel):
    __tablename__ = "reviews"
    __table_args__ = (
        # Only a location of the same business.
        ForeignKeyConstraint(
            ["location_id", "business_id"], ["locations.id", "locations.business_id"],
            name="fk_reviews_location_business", ondelete="CASCADE",
        ),
        # Without the Google account, which may change when a location is linked again.
        UniqueConstraint("business_id", "google_location_name", "google_review_id", name="uq_reviews_google_review"),
        Index("ix_reviews_business_google_created", "business_id", "google_created_at"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_reviews_rating"),
        CheckConstraint(
            "(google_review_id IS NULL AND google_location_name IS NULL AND google_created_at IS NULL "
            "AND google_updated_at IS NULL AND google_synced_at IS NULL AND google_removed_at IS NULL "
            "AND google_reply_text IS NULL) OR "
            "(google_review_id <> '' AND google_location_name ~ '^locations/[0-9]+$' "
            "AND google_review_id IS NOT NULL AND google_location_name IS NOT NULL "
            "AND google_created_at IS NOT NULL AND google_updated_at IS NOT NULL AND google_synced_at IS NOT NULL)",
            name="ck_reviews_google_identity",
        ).ddl_if(dialect="postgresql"),  # "~" is PostgreSQL syntax; verify_*.py build SQLite tables
        CheckConstraint(
            "(google_reply_text IS NOT NULL OR (google_reply_updated_at IS NULL AND google_reply_state IS NULL)) "
            "AND (google_reply_state IS NULL OR google_reply_state IN ('PENDING', 'APPROVED', 'REJECTED')) "
            "AND (google_reply_violation IS NULL OR google_reply_state IS NOT DISTINCT FROM 'REJECTED')",
            name="ck_reviews_google_reply",
        ),
        CheckConstraint(
            "google_posting_status IN ('NOT_CONNECTED', 'NOT_AVAILABLE') "
            "OR (google_posting_status IN ('PENDING', 'POSTED', 'FAILED') "
            "AND google_review_id IS NOT NULL AND google_posting_attempted_at IS NOT NULL)",
            name="ck_reviews_google_posting",
        ),
        # The form sends the same id again if it repeats a request, so a review is saved once.
        UniqueConstraint("business_id", "manual_request_id", name="uq_reviews_manual_request"),
        CheckConstraint(
            "(manual_source IS NULL OR manual_source IN "
            "('in_person', 'phone', 'email', 'message', 'feedback_form', 'other')) "
            "AND (google_review_id IS NULL OR "
            "(manual_source IS NULL AND manual_date IS NULL AND manual_request_id IS NULL))",
            name="ck_reviews_manual",
        ),
    )

    reviewer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_initials: Mapped[str] = mapped_column(String(10), default="EV", nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    review_date: Mapped[str] = mapped_column(String(100), default="Just now", nullable=False)
    
    sentiment: Mapped[str] = mapped_column(String(50), default="Positive", nullable=False)  # Positive, Neutral, Negative
    ai_draft: Mapped[str] = mapped_column(Text, default="", nullable=False)
    user_action: Mapped[str] = mapped_column(String(50), default="Pending", nullable=False)  # Pending, YES, EDIT, SKIP
    reply_status: Mapped[str] = mapped_column(String(50), default="Waiting", nullable=False)  # Waiting, Posted, Pending, Skipped, Failed
    final_reply_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_engine: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ai_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ai_tone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ai_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ai_generated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sentiment_source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    sentiment_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sentiment_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # --- WhatsApp YES / EDIT / SKIP approval flow -------------------------------
    # whatsapp_action records the action taken *over WhatsApp* (YES/EDIT/SKIP). It stays
    # NULL when the review was handled from the dashboard, so the two channels remain
    # distinguishable without overloading `user_action`.
    whatsapp_action: Mapped[Optional[str]] = mapped_column(String(20), default=None, nullable=True)
    # Canonical lifecycle: WAITING -> APPROVED | EDITING -> EDITED | SKIPPED.
    action_status: Mapped[str] = mapped_column(String(20), default="WAITING", nullable=False)

    # --- Added by the customer. Always empty for a review from Google ------------
    # Where the customer got it; NULL for reviews that were added before this was asked.
    manual_source: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    # When it was given, as entered. `created_at` is when it was added.
    manual_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    manual_request_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    # --- Google: what Google says. Only synchronization writes these -------------
    # All empty for a review that did not come from Google.
    google_location_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # locations/123
    google_review_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    google_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    google_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # When Google last returned this review. Its policy allows storing content for 30 days.
    google_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    google_removed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # The reply on Google now, whoever wrote it. It is public once the state is APPROVED.
    google_reply_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    google_reply_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    google_reply_state: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    google_reply_violation: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # --- Google: our own last attempt to publish a reply -------------------------
    # PENDING: sent, outcome not known yet. POSTED: accepted by Google, which then
    # moderates it (google_reply_state). Nothing publishes yet, so only NOT_CONNECTED occurs.
    google_posting_status: Mapped[str] = mapped_column(String(30), default="NOT_CONNECTED", nullable=False)
    google_posting_attempted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    google_posting_error: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # GoogleError.code
    google_posting_user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL", name="fk_reviews_google_posting_user"), nullable=True
    )

    location_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    location: Mapped["Location"] = relationship(
        "Location",
        back_populates="reviews",
        primaryjoin="foreign(Review.location_id) == Location.id",
    )
    business: Mapped["Business"] = relationship("Business", back_populates="reviews")
    whatsapp_alerts: Mapped[list["WhatsAppReviewAlert"]] = relationship(
        "WhatsAppReviewAlert", back_populates="review", cascade="all, delete-orphan"
    )

    @classmethod
    def with_details(cls):
        """Loader options for everything that is shown about a review, without a query for each."""
        return selectinload(cls.location), selectinload(cls.whatsapp_alerts)

    # Usable on a review and in a query, so that counts and lists always agree.

    @hybrid_property
    def received_at(self) -> datetime:
        """When the customer wrote it. `created_at` is when we stored it: for a review imported
        from Google that can be years later."""
        return self.google_created_at or self.created_at

    @received_at.inplace.expression
    @classmethod
    def _received_at(cls):
        return func.coalesce(cls.google_created_at, cls.created_at)

    @hybrid_property
    def has_google_reply(self) -> bool:
        """Google has a reply, whoever wrote it. One it still moderates counts, a rejected one does not."""
        return self.google_reply_text is not None and self.google_reply_state != "REJECTED"

    @has_google_reply.inplace.expression
    @classmethod
    def _has_google_reply(cls):
        return and_(cls.google_reply_text.is_not(None), func.coalesce(cls.google_reply_state, "") != "REJECTED")

    @property
    def published_by_us(self) -> bool:
        """TickReply published a reply, and Google confirmed it. Not an approval, not a reply that
        was found on Google, and not one that Google still moderates or has rejected."""
        return self.google_posting_status == "POSTED" and self.google_reply_state in (None, "APPROVED")

    @hybrid_property
    def reply_stage(self) -> str:
        """Where the reply is, in one word for every page. Only PUBLISHED and REPLIED_ON_GOOGLE
        are public; an approval in TickReply publishes nothing."""
        if self.published_by_us:
            return "PUBLISHED"
        if self.google_reply_state == "PENDING" or self.google_posting_status == "PENDING":
            return "UNCONFIRMED"
        if self.has_google_reply:
            return "REPLIED_ON_GOOGLE"
        if self.google_posting_status == "FAILED":
            return "FAILED"
        # A decision made here is newer than the rejection of a reply that was written on Google.
        if self.google_reply_state == "REJECTED" and (
            self.google_posting_status == "POSTED" or self.action_status == "WAITING"
        ):
            return "REJECTED"
        return self.action_status or "WAITING"

    @reply_stage.inplace.expression
    @classmethod
    def _reply_stage(cls):
        # Keep in step with the property above; tests/test_product_honesty.py compares them.
        state, posting = cls.google_reply_state, cls.google_posting_status
        return case(
            (and_(posting == "POSTED", or_(state.is_(None), state == "APPROVED")), "PUBLISHED"),
            (or_(state == "PENDING", posting == "PENDING"), "UNCONFIRMED"),
            (cls.has_google_reply, "REPLIED_ON_GOOGLE"),
            (posting == "FAILED", "FAILED"),
            (and_(state == "REJECTED", or_(posting == "POSTED", cls.action_status == "WAITING")), "REJECTED"),
            else_=func.coalesce(func.nullif(cls.action_status, ""), "WAITING"),
        )

    @property
    def shown_date(self) -> str:
        """Manual reviews are stored with "Just now", which is only true for a moment."""
        if self.manual_date:
            return f"{self.manual_date.day} {self.manual_date:%b %Y}"
        if self.review_date and self.review_date != "Just now":
            return self.review_date
        return f"{self.received_at.day} {self.received_at:%b %Y}"

    @hybrid_property
    def awaiting_reply(self) -> bool:
        """Nobody decided about it in TickReply, and nobody replied on Google."""
        return "Pending" in (self.user_action, self.reply_status) and not self.has_google_reply

    @awaiting_reply.inplace.expression
    @classmethod
    def _awaiting_reply(cls):
        return and_(or_(cls.user_action == "Pending", cls.reply_status == "Pending"), not_(cls.has_google_reply))

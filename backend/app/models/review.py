from datetime import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import String, Text, ForeignKey, Integer, Float, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business
    from app.models.location import Location
    from app.models.whatsapp_alert import WhatsAppReviewAlert


class Review(TimeStampedModel):
    __tablename__ = "reviews"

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
    # Google Business Profile is NOT integrated yet. This field is deliberately never
    # set to POSTED by any code path until that API exists.
    google_posting_status: Mapped[str] = mapped_column(String(30), default="NOT_CONNECTED", nullable=False)

    location_id: Mapped[int] = mapped_column(Integer, ForeignKey("locations.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)

    # Relationships
    location: Mapped["Location"] = relationship("Location", back_populates="reviews")
    business: Mapped["Business"] = relationship("Business", back_populates="reviews")
    whatsapp_alerts: Mapped[list["WhatsAppReviewAlert"]] = relationship(
        "WhatsAppReviewAlert", back_populates="review", cascade="all, delete-orphan"
    )

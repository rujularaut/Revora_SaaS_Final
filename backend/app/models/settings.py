from typing import Optional, TYPE_CHECKING
from sqlalchemy import String, Text, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business


class AISettings(TimeStampedModel):
    __tablename__ = "ai_settings"

    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    default_tone: Mapped[str] = mapped_column(String(50), default="Warm", nullable=False)
    custom_instructions: Mapped[str] = mapped_column(Text, default="Always thank customers warmly, keep replies short, and mention our business name.", nullable=False)
    language_preference: Mapped[str] = mapped_column(String(50), default="Auto-detect", nullable=False)
    automation_mode: Mapped[str] = mapped_column(String(50), default="Safe", nullable=False)

    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="ai_settings")


class WhatsAppSettings(TimeStampedModel):
    __tablename__ = "whatsapp_settings"

    business_id: Mapped[int] = mapped_column(Integer, ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    # Negative-review alert destination. None means "not configured yet" so a
    # placeholder is never dialed; alerts are skipped until a real number is saved.
    phone_number: Mapped[Optional[str]] = mapped_column(String(50), default=None, nullable=True)
    channel: Mapped[str] = mapped_column(String(50), default="WhatsApp", nullable=False)
    frequency: Mapped[str] = mapped_column(String(50), default="Instant", nullable=False)
    alert_template: Mapped[Optional[str]] = mapped_column(Text, default="🚨 TICKREPLY URGENT REVIEW ALERT 🚨\nLocation: {location}\nCustomer: {customer}\nRating: {rating}/5 stars\nReview: \"{review_text}\"\nSuggested Reply: {ai_reply}", nullable=True)

    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="whatsapp_settings")

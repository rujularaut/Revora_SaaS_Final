from datetime import datetime
from typing import Optional, TYPE_CHECKING
from sqlalchemy import DateTime, String, Text, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.whatsapp import normalize_phone_number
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
    # The customer agreed to alerts on this number. It holds for no other one, so saving another
    # number, on whichever page, turns alerts off until they agree again.
    opted_in_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    opted_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    channel: Mapped[str] = mapped_column(String(50), default="WhatsApp", nullable=False)
    frequency: Mapped[str] = mapped_column(String(50), default="Instant", nullable=False)
    alert_template: Mapped[Optional[str]] = mapped_column(Text, default="🚨 TICKREPLY URGENT REVIEW ALERT 🚨\nLocation: {location}\nCustomer: {customer}\nRating: {rating}/5 stars\nReview: \"{review_text}\"\nSuggested Reply: {ai_reply}", nullable=True)

    # Relationships
    business: Mapped["Business"] = relationship("Business", back_populates="whatsapp_settings")

    @property
    def alert_recipient(self) -> Optional[str]:
        """The number that alerts may go to, or None."""
        phone = normalize_phone_number(self.phone_number)
        return phone if phone is not None and phone == self.opted_in_phone else None

    @property
    def alerts_enabled(self) -> bool:
        return self.alert_recipient is not None

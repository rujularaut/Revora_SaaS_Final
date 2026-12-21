"""Webhook messages that were already handled."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class WebhookMessage(Base):
    """One row per provider message, written in the transaction that applies the message. A
    repeated or replayed delivery finds the row and does nothing. No sender and no content."""
    __tablename__ = "webhook_messages"

    message_id: Mapped[str] = mapped_column(String(64), primary_key=True)  # Twilio's MessageSid
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

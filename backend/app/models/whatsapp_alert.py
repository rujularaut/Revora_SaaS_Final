"""Outbound WhatsApp review alerts and their conversation state.

One row is created per outbound alert. It is what lets an inbound WhatsApp message be
associated with the exact Revora review it belongs to, without relying on the visible
button text, the review text or the customer name.

Why a dedicated table rather than columns on ``reviews``:

* the lifecycle below is a property of the *conversation*, not of the review;
* one review may legitimately be alerted more than once (resend, retry, two phones);
* a single user can have two different reviews in ``EDITING`` at the same time;
* it keeps an audit trail (``twilio_message_sid``) of what was actually sent.

The table never stores a review id in a user-visible message, and
``recipient_phone`` is never returned by an API response or written to a log.
"""
from datetime import datetime
from typing import Optional, TYPE_CHECKING

from sqlalchemy import CheckConstraint, String, ForeignKey, Integer, DateTime, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimeStampedModel

if TYPE_CHECKING:
    from app.models.business import Business
    from app.models.review import Review

# Conversation lifecycle of an outbound alert.
ALERT_OPEN = "OPEN"
ALERT_EDITING = "EDITING"
ALERT_CONSUMED_YES = "CONSUMED_YES"
ALERT_CONSUMED_EDIT = "CONSUMED_EDIT"
ALERT_CONSUMED_SKIP = "CONSUMED_SKIP"
ALERT_EXPIRED = "EXPIRED"

#: States an inbound message is still allowed to act on.
OPEN_ALERT_STATES = (ALERT_OPEN, ALERT_EDITING)
#: States that are finished and must never be acted on again.
CLOSED_ALERT_STATES = (ALERT_CONSUMED_YES, ALERT_CONSUMED_EDIT, ALERT_CONSUMED_SKIP, ALERT_EXPIRED)

# Delivery of the message, independent of the conversation: see app/core/whatsapp_outbox.py.
QUEUED = "QUEUED"
SENDING = "SENDING"
ACCEPTED = "ACCEPTED"
DELIVERED = "DELIVERED"
FAILED = "FAILED"
UNKNOWN = "UNKNOWN"
CANCELLED = "CANCELLED"

#: The only event that sends an alert. A review can have one alert for each event.
EVENT_REVIEW_ADDED = "review_added"


class WhatsAppReviewAlert(TimeStampedModel):
    __tablename__ = "whatsapp_review_alerts"

    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    business_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Normalized E.164 destination, used to match the inbound Twilio "From" field.
    # Never exposed in an API response and never logged in full.
    recipient_phone: Mapped[str] = mapped_column(String(50), nullable=False, index=True)

    # OPEN -> EDITING -> CONSUMED_YES | CONSUMED_EDIT | CONSUMED_SKIP | EXPIRED
    alert_state: Mapped[str] = mapped_column(String(30), default="OPEN", nullable=False, index=True)

    # Audit only: the SID Twilio returned for the outbound template message.
    twilio_message_sid: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # When Twilio accepted it.
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # NULL for alerts from before there were events.
    event: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(20), default=UNKNOWN, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # A code of ours or of Twilio, never a message: those can quote the number.
    error_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    review: Mapped["Review"] = relationship("Review", back_populates="whatsapp_alerts")
    business: Mapped["Business"] = relationship("Business")

    __table_args__ = (
        # Inbound lookup is always "newest alert for this phone in this state".
        Index("ix_whatsapp_alert_phone_state", "recipient_phone", "alert_state"),
        Index("ix_whatsapp_alert_delivery", "delivery_status", "next_attempt_at"),
        UniqueConstraint("review_id", "event", name="uq_whatsapp_alert_event"),
        CheckConstraint(
            "delivery_status IN ('QUEUED', 'SENDING', 'ACCEPTED', 'DELIVERED', 'FAILED', 'UNKNOWN', 'CANCELLED')",
            name="ck_whatsapp_alert_delivery",
        ),
    )
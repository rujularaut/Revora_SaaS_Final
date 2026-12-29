"""Inbound WhatsApp YES / EDIT / SKIP review approval workflow.

This module is deliberately free of HTTP concerns: it parses what Twilio sent,
decides which review the message belongs to, and applies the state transition. The
router owns signature validation and sending the reply.

Hard rules enforced here:

* A review is resolved from the sender's phone number and the stored alert row only.
  The visible button text, the review text and the customer name are never used as an
  identifier.
* A button acts on the alert it belongs to. If that is not certain, nothing is changed.
* The number must still be the alert number of an active business.
* Every Twilio message is applied once, however often it is delivered.
* Nothing in this module calls the Google Business Profile API. The rules for changing a
  review are in ``review_decisions``, shared with the dashboard.
* Logs carry ids and state transitions only - never a phone number, never the message
  body, never the review text and never the customer's name.
"""
import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.review_decisions import MAX_REPLY_BYTES, AlreadyPublished, NoReplyText, ReplyTooLong, decide, start_edit
from app.core.subscription import access_problem
from app.models.business import Business
from app.models.review import Review
from app.models.settings import WhatsAppSettings
from app.models.user import User
from app.models.webhook import WebhookMessage
from app.models.whatsapp_alert import (
    ALERT_CONSUMED_EDIT,
    ALERT_CONSUMED_SKIP,
    ALERT_CONSUMED_YES,
    ALERT_EDITING,
    ALERT_EXPIRED,
    ALERT_OPEN,
    WhatsAppReviewAlert,
)
from app.core.whatsapp import normalize_phone_number

logger = logging.getLogger(__name__)

# Developer payload IDs configured on the WhatsApp template's quick replies.
REVIEW_YES_PAYLOAD = "review_yes"
REVIEW_EDIT_PAYLOAD = "review_edit"
REVIEW_SKIP_PAYLOAD = "review_skip"

ACTION_YES = "YES"
ACTION_EDIT = "EDIT"
ACTION_SKIP = "SKIP"

# Classification of an inbound message.
KIND_YES = "YES"
KIND_EDIT = "EDIT"
KIND_SKIP = "SKIP"
KIND_TEXT = "TEXT"
KIND_UNKNOWN = "UNKNOWN"
KIND_EMPTY = "EMPTY"
KIND_MEDIA = "MEDIA"
KIND_INVALID_SENDER = "INVALID_SENDER"
KIND_DUPLICATE = "DUPLICATE"
KIND_STOP = "STOP"

#: As a whole message. Never saved as a reply, also if we just asked for one.
STOP_WORDS = ("STOP", "STOPALL", "UNSUBSCRIBE")

MAX_EDIT_REPLY_CHARS = 4000

_HELP_REPLY = (
    "Send YES, EDIT or SKIP using the buttons on the review alert to choose what "
    "TickReply should do next."
)


@dataclass
class InboundOutcome:
    """What the workflow decided, so the router can reply without re-querying."""

    kind: str
    handled: bool = False
    review_id: Optional[int] = None
    alert_id: Optional[int] = None
    action_status: Optional[str] = None
    whatsapp_action: Optional[str] = None
    reply_text: Optional[str] = None
    reason: Optional[str] = None

    def as_log_fields(self) -> Dict[str, Any]:
        """Fields that are safe to log (ids and states only)."""
        return {
            "kind": self.kind,
            "review_id": self.review_id,
            "alert_id": self.alert_id,
            "action_status": self.action_status,
            "whatsapp_action": self.whatsapp_action,
            "reason": self.reason,
        }


def parse_incoming(form: Dict[str, str]) -> Dict[str, Any]:
    """Pull the Twilio inbound fields out of the form payload.

    Twilio sends ``From``, ``To``, ``Body``, ``ButtonPayload`` and ``ButtonText``.
    ``NumMedia`` is read so that a photo is never mistaken for an edited reply.
    """
    def pick(*names: str) -> Optional[str]:
        for name in names:
            value = form.get(name)
            if value not in (None, ""):
                return value
        return None

    try:
        num_media = int(pick("NumMedia") or 0)
    except (TypeError, ValueError):
        num_media = 0

    return {
        "from": pick("From", "from"),
        "to": pick("To", "to"),
        "body": pick("Body", "body"),
        "button_payload": pick("ButtonPayload", "buttonPayload"),
        "button_text": pick("ButtonText", "buttonText"),
        "message_sid": pick("MessageSid", "messageSid"),
        # The message whose button was pressed, or that was quoted.
        "replied_to_sid": pick("OriginalRepliedMessageSid", "originalRepliedMessageSid"),
        "num_media": num_media,
    }


def classify_incoming(button_payload: Optional[str], body: Optional[str]) -> str:
    """Map an inbound message to one of the workflow kinds.

    An unknown quick-reply payload is deliberately *not* treated as free text, so a
    template change can never silently overwrite a review.
    """
    payload = (button_payload or "").strip().lower()
    if payload:
        if payload == REVIEW_YES_PAYLOAD:
            return KIND_YES
        if payload == REVIEW_EDIT_PAYLOAD:
            return KIND_EDIT
        if payload == REVIEW_SKIP_PAYLOAD:
            return KIND_SKIP
        return KIND_UNKNOWN

    if not (body or "").strip():
        return KIND_EMPTY
    return KIND_TEXT


async def is_first_delivery(db: AsyncSession, message_sid: str) -> bool:
    """Remember this message in the caller's transaction. A parallel delivery of the same one
    waits here until that transaction ends; if it fails, the message can be delivered again."""
    try:
        async with db.begin_nested():
            db.add(WebhookMessage(message_id=message_sid))
        return True
    except IntegrityError:
        return False


async def _alerts(db: AsyncSession, recipient_phone: str, state: str) -> List[WhatsAppReviewAlert]:
    """The alerts of this phone in this state, the one used last first."""
    stmt = (
        select(WhatsAppReviewAlert)
        .where(
            WhatsAppReviewAlert.recipient_phone == recipient_phone,
            WhatsAppReviewAlert.alert_state == state,
        )
        .order_by(desc(WhatsAppReviewAlert.updated_at), desc(WhatsAppReviewAlert.id))
    )
    return list((await db.execute(stmt)).scalars())


async def _is_current_number(db: AsyncSession, business_id: int, phone: str) -> bool:
    """Alerts stay open after the owner saved another number, or closed the account."""
    row = (
        await db.execute(
            select(User.is_active, User.phone, WhatsAppSettings.phone_number)
            .join(Business, Business.user_id == User.id)
            .outerjoin(WhatsAppSettings, WhatsAppSettings.business_id == Business.id)
            .where(Business.id == business_id)
        )
    ).first()
    return row is not None and row.is_active and normalize_phone_number(row.phone_number or row.phone) == phone


def _truncate(text: str) -> str:
    text = text.strip()
    if len(text) <= MAX_EDIT_REPLY_CHARS:
        return text
    return text[: MAX_EDIT_REPLY_CHARS - 1].rstrip() + "…"


async def handle_incoming_message(db: AsyncSession, incoming: Dict[str, Any]) -> InboundOutcome:
    """Resolve the review for an inbound message and apply the state transition.

    The caller is responsible for committing; this function only mutates the ORM
    objects it loaded so a single commit applies the whole transition.
    """
    sender = normalize_phone_number(incoming.get("from"))
    if not sender:
        logger.warning("WhatsApp inbound ignored: sender number is missing or invalid.")
        return InboundOutcome(kind=KIND_INVALID_SENDER, reason="invalid_sender")

    kind = classify_incoming(incoming.get("button_payload"), incoming.get("body"))

    if kind == KIND_EMPTY:
        return InboundOutcome(kind=kind, reason="empty_message")

    if kind == KIND_TEXT and (incoming.get("body") or "").strip().upper() in STOP_WORDS:
        await db.execute(
            update(WhatsAppSettings)
            .where(WhatsAppSettings.opted_in_phone == sender)
            .values(opted_in_phone=None, opted_in_at=None)
            .execution_options(synchronize_session=False)
        )
        return InboundOutcome(
            kind=KIND_STOP,
            handled=True,
            reply_text="WhatsApp alerts are turned off for this number. You can turn them on again in TickReply.",
        )

    if kind == KIND_UNKNOWN:
        logger.info("WhatsApp inbound ignored: unrecognised quick-reply payload.")
        return InboundOutcome(kind=kind, reply_text=_HELP_REPLY, reason="unknown_payload")

    if kind == KIND_TEXT and int(incoming.get("num_media") or 0) > 0:
        return InboundOutcome(kind=KIND_MEDIA, reply_text=_HELP_REPLY, reason="media_only")

    # Quick replies act on an alert that is still open; free text continues a reply
    # the user was explicitly asked to write (alert state EDITING).
    state = ALERT_EDITING if kind == KIND_TEXT else ALERT_OPEN
    alerts = await _alerts(db, sender, state)
    replied_to = incoming.get("replied_to_sid")
    alert = next((a for a in alerts if replied_to and a.twilio_message_sid == replied_to), None)
    if alert is None and kind == KIND_TEXT and alerts:
        alert = alerts[0]  # The text we asked for last; it may quote that question, not the alert.
    elif alert is None and not replied_to and len(alerts) == 1:
        alert = alerts[0]
    elif alert is None and not replied_to and alerts:
        # Guessing could approve the reply to another customer.
        return InboundOutcome(
            kind=kind,
            reason="ambiguous_alert",
            reply_text="Several reviews are waiting, so nothing was changed. Please decide in TickReply.",
        )

    if alert is None or not await _is_current_number(db, alert.business_id, sender):
        logger.info(
            "WhatsApp inbound ignored: no matching alert for this sender (kind=%s).", kind
        )
        return InboundOutcome(
            kind=kind,
            reason="no_alert_for_sender",
            reply_text="There is no review waiting for your reply right now.",
        )

    # Lock the review before its alert, as the dashboard does, then look again: another
    # message or the dashboard may have been faster.
    refreshed = {"populate_existing": True}
    review = (
        await db.execute(
            select(Review).where(Review.id == alert.review_id).with_for_update().execution_options(**refreshed)
        )
    ).scalars().first()
    alert = (
        await db.execute(
            select(WhatsAppReviewAlert)
            .where(WhatsAppReviewAlert.id == alert.id)
            .with_for_update()
            .execution_options(**refreshed)
        )
    ).scalars().first()
    if review is None or alert is None or alert.alert_state != state:
        return InboundOutcome(
            kind=kind,
            reason="alert_already_closed",
            reply_text="That review was already handled, so nothing was changed.",
        )

    if await access_problem(db, review.business_id, review.location_id) is not None:
        # The alert stays open, so it can be answered once there is a plan for it.
        return InboundOutcome(
            kind=kind,
            review_id=review.id,
            alert_id=alert.id,
            reason="not_in_plan",
            reply_text="Your TickReply plan does not cover this review right now, so nothing was changed.",
        )

    try:
        return _apply(kind, review, alert, incoming.get("body") or "")
    except AlreadyPublished:
        alert.alert_state = ALERT_EXPIRED
        return InboundOutcome(
            kind=kind,
            review_id=review.id,
            alert_id=alert.id,
            reason="already_published",
            reply_text="The reply to that review was already sent to Google, so nothing was changed.",
        )
    except NoReplyText:
        return InboundOutcome(
            kind=kind,
            review_id=review.id,
            alert_id=alert.id,
            reason="no_reply_text",
            reply_text="There is no reply to approve yet. Choose EDIT to write one.",
        )
    except ReplyTooLong:
        # The alert stays as it is, so the next message or button can still answer it.
        return InboundOutcome(
            kind=kind,
            review_id=review.id,
            alert_id=alert.id,
            reason="reply_too_long",
            reply_text=(
                f"That reply is too long, so nothing was saved. Google allows {MAX_REPLY_BYTES} bytes; emoji and "
                "non-English letters count as several. "
                + ("Please send a shorter one." if kind == KIND_TEXT else "Choose EDIT to write a shorter one.")
            ),
        )


def _apply(kind: str, review: Review, alert: WhatsAppReviewAlert, body: str) -> InboundOutcome:
    if kind == KIND_YES:
        decide(review, ACTION_YES)
        alert.alert_state, action = ALERT_CONSUMED_YES, ACTION_YES
        reply = (
            "Approved. The suggested reply was saved to this review. "
            "Posting to Google is not connected yet, so nothing was published."
        )
    elif kind == KIND_EDIT:
        start_edit(review)
        alert.alert_state, action = ALERT_EDITING, ACTION_EDIT
        reply = (
            "Please reply with the message you want to send for this review. "
            "Your next message will be saved as the edited reply."
        )
    elif kind == KIND_SKIP:
        decide(review, ACTION_SKIP)
        alert.alert_state, action = ALERT_CONSUMED_SKIP, ACTION_SKIP
        reply = "Skipped. No reply was saved for this review."
    else:
        decide(review, ACTION_EDIT, _truncate(body))
        alert.alert_state, action = ALERT_CONSUMED_EDIT, ACTION_EDIT
        reply = (
            "Thanks! Your reply was saved and the review is marked EDITED. "
            "Posting to Google is not connected yet, so nothing was published."
        )
    review.whatsapp_action = action
    logger.info("WhatsApp %s applied to review %s (alert %s).", kind, review.id, alert.id)
    return InboundOutcome(
        kind=kind,
        handled=True,
        review_id=review.id,
        alert_id=alert.id,
        action_status=review.action_status,
        whatsapp_action=action,
        reply_text=reply,
    )

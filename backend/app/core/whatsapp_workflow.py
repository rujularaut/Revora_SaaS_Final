"""Inbound WhatsApp YES / EDIT / SKIP review approval workflow.

This module is deliberately free of HTTP concerns: it parses what Twilio sent,
decides which review the message belongs to, and applies the state transition. The
router owns signature validation and sending the reply.

Hard rules enforced here:

* A review is resolved from the sender's phone number and the stored alert row only.
  The visible button text, the review text and the customer name are never used as an
  identifier.
* Nothing in this module calls the Google Business Profile API, because it does not
  exist yet. ``google_posting_status`` is therefore only ever ``NOT_CONNECTED``.
* Logs carry ids and state transitions only - never a phone number, never the message
  body, never the review text and never the customer's name.
"""
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review import Review
from app.models.whatsapp_alert import (
    ALERT_CONSUMED_EDIT,
    ALERT_CONSUMED_SKIP,
    ALERT_CONSUMED_YES,
    ALERT_EDITING,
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

ACTION_STATUS_WAITING = "WAITING"
ACTION_STATUS_APPROVED = "APPROVED"
ACTION_STATUS_EDITING = "EDITING"
ACTION_STATUS_EDITED = "EDITED"
ACTION_STATUS_SKIPPED = "SKIPPED"

# Google Business Profile is not integrated yet. No code path may write POSTED.
GOOGLE_NOT_CONNECTED = "NOT_CONNECTED"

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
    google_posting_status: str = GOOGLE_NOT_CONNECTED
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
async def _latest_alert(
    db: AsyncSession,
    recipient_phone: str,
    state: str,
) -> Optional[WhatsAppReviewAlert]:
    """Newest alert for this phone in the given state - the correlation lookup."""
    stmt = (
        select(WhatsAppReviewAlert)
        .where(
            WhatsAppReviewAlert.recipient_phone == recipient_phone,
            WhatsAppReviewAlert.alert_state == state,
        )
        .order_by(desc(WhatsAppReviewAlert.id))
        .limit(1)
    )
    result = await db.execute(stmt)
    return result.scalars().first()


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

    if kind == KIND_UNKNOWN:
        logger.info("WhatsApp inbound ignored: unrecognised quick-reply payload.")
        return InboundOutcome(kind=kind, reply_text=_HELP_REPLY, reason="unknown_payload")

    if kind == KIND_TEXT and int(incoming.get("num_media") or 0) > 0:
        return InboundOutcome(kind=KIND_MEDIA, reply_text=_HELP_REPLY, reason="media_only")

    # Quick replies act on an alert that is still open; free text continues a reply
    # the user was explicitly asked to write (alert state EDITING).
    alert = await _latest_alert(db, sender, ALERT_EDITING if kind == KIND_TEXT else ALERT_OPEN)
    if not alert:
        logger.info(
            "WhatsApp inbound ignored: no matching alert for this sender (kind=%s).", kind
        )
        return InboundOutcome(
            kind=kind,
            reason="no_alert_for_sender",
            reply_text=(
                "There is no review waiting for your reply right now."
                if kind == KIND_TEXT
                else _HELP_REPLY
            ),
        )

    review_result = await db.execute(select(Review).where(Review.id == alert.review_id))
    review = review_result.scalars().first()
    if not review:
        # The review was deleted while the alert was open; close the alert.
        alert.alert_state = ALERT_CONSUMED_SKIP
        logger.info("WhatsApp alert %s has no review row; alert closed.", alert.id)
        return InboundOutcome(
            kind=kind,
            alert_id=alert.id,
            reason="review_missing",
            reply_text="That review is no longer available.",
        )

    if kind == KIND_YES:
        return _apply_yes(review, alert)
    if kind == KIND_EDIT:
        return _apply_edit(review, alert)
    if kind == KIND_SKIP:
        return _apply_skip(review, alert)
    return _apply_edited_reply(review, alert, incoming.get("body") or "")
def _apply_yes(review: Review, alert: WhatsAppReviewAlert) -> InboundOutcome:
    """Approve the Gemini draft. No Google call: the API is not integrated."""
    review.user_action = ACTION_YES
    review.whatsapp_action = ACTION_YES
    review.action_status = ACTION_STATUS_APPROVED
    review.reply_status = "Approved"
    # The Gemini draft is preserved as the approved text; it is never discarded.
    if not review.final_reply_text:
        review.final_reply_text = review.ai_draft
    review.google_posting_status = GOOGLE_NOT_CONNECTED
    alert.alert_state = ALERT_CONSUMED_YES

    logger.info("WhatsApp YES approved review %s (alert %s).", review.id, alert.id)
    return InboundOutcome(
        kind=KIND_YES,
        handled=True,
        review_id=review.id,
        alert_id=alert.id,
        action_status=ACTION_STATUS_APPROVED,
        whatsapp_action=ACTION_YES,
        google_posting_status=GOOGLE_NOT_CONNECTED,
        reply_text=(
            "Approved. The suggested reply was saved to this review. "
            "Posting to Google is not connected yet, so nothing was published."
        ),
    )


def _apply_edit(review: Review, alert: WhatsAppReviewAlert) -> InboundOutcome:
    """Ask for an edited reply and remember the conversation for the next message."""
    review.user_action = ACTION_EDIT
    review.whatsapp_action = ACTION_EDIT
    review.action_status = ACTION_STATUS_EDITING
    review.reply_status = "Editing"
    review.google_posting_status = GOOGLE_NOT_CONNECTED
    alert.alert_state = ALERT_EDITING

    logger.info("WhatsApp EDIT started for review %s (alert %s).", review.id, alert.id)
    return InboundOutcome(
        kind=KIND_EDIT,
        handled=True,
        review_id=review.id,
        alert_id=alert.id,
        action_status=ACTION_STATUS_EDITING,
        whatsapp_action=ACTION_EDIT,
        google_posting_status=GOOGLE_NOT_CONNECTED,
        reply_text=(
            "Please reply with the message you want to send for this review. "
            "Your next message will be saved as the edited reply."
        ),
    )


def _apply_skip(review: Review, alert: WhatsAppReviewAlert) -> InboundOutcome:
    review.user_action = ACTION_SKIP
    review.whatsapp_action = ACTION_SKIP
    review.action_status = ACTION_STATUS_SKIPPED
    review.reply_status = "Skipped"
    review.google_posting_status = GOOGLE_NOT_CONNECTED
    alert.alert_state = ALERT_CONSUMED_SKIP

    logger.info("WhatsApp SKIP recorded for review %s (alert %s).", review.id, alert.id)
    return InboundOutcome(
        kind=KIND_SKIP,
        handled=True,
        review_id=review.id,
        alert_id=alert.id,
        action_status=ACTION_STATUS_SKIPPED,
        whatsapp_action=ACTION_SKIP,
        google_posting_status=GOOGLE_NOT_CONNECTED,
        reply_text="Skipped. No reply was saved for this review.",
    )


def _apply_edited_reply(review: Review, alert: WhatsAppReviewAlert, body: str) -> InboundOutcome:
    """Store the user's own text as the final reply. Still no Google call."""
    edited_reply = _truncate(body)
    if not edited_reply:
        return InboundOutcome(
            kind=KIND_EMPTY,
            review_id=review.id,
            alert_id=alert.id,
            reason="empty_edit_reply",
            reply_text="Please send the reply text you want to use.",
        )

    review.final_reply_text = edited_reply
    review.action_status = ACTION_STATUS_EDITED
    review.reply_status = "Edited"
    review.whatsapp_action = ACTION_EDIT
    review.google_posting_status = GOOGLE_NOT_CONNECTED
    alert.alert_state = ALERT_CONSUMED_EDIT

    logger.info("WhatsApp EDIT completed for review %s (alert %s).", review.id, alert.id)
    return InboundOutcome(
        kind=KIND_TEXT,
        handled=True,
        review_id=review.id,
        alert_id=alert.id,
        action_status=ACTION_STATUS_EDITED,
        whatsapp_action=ACTION_EDIT,
        google_posting_status=GOOGLE_NOT_CONNECTED,
        reply_text=(
            "Thanks! Your reply was saved and the review is marked EDITED. "
            "Posting to Google is not connected yet, so nothing was published."
        ),
    )
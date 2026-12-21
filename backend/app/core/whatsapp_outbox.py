"""Sends the WhatsApp alert about a negative review, at most once.

* The alert is stored in the same transaction as the review, so there is never one without the
  other, and a repeated request finds both. It is sent after that, so that no problem of Twilio
  can undo or delay the review.
* Only for reviews that the customer added; never for one from Google, and never for a change.
* Only while WHATSAPP_NOTIFICATIONS_ENABLED is on and the customer has turned alerts on for this
  very number. Both are checked again right before sending.
* Twilio cannot recognise a repeated request. So a message is only sent again if the first
  attempt certainly did not reach it. If that is not certain, the state is UNKNOWN and stays so
  unless Twilio reports the message itself: a missing alert is better than two.

QUEUED -> SENDING -> ACCEPTED -> DELIVERED. Also FAILED, UNKNOWN and CANCELLED (not sent on
purpose). ACCEPTED is no delivery: that takes a report of Twilio, see record_report.

Logs contain ids, states and codes; never a number, a name or a text.
"""
import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core import whatsapp
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.review_metrics import is_negative
from app.core.subscription import access_problem
from app.models.business import Business
from app.models.review import Review
from app.models.settings import WhatsAppSettings
from app.models.user import User
from app.models.whatsapp_alert import (
    ACCEPTED, ALERT_EXPIRED, ALERT_OPEN, CANCELLED, DELIVERED, EVENT_REVIEW_ADDED, FAILED, OPEN_ALERT_STATES, QUEUED,
    SENDING, UNKNOWN, WhatsAppReviewAlert as Alert,
)

logger = logging.getLogger(__name__)

#: Waiting time after each attempt that did not reach Twilio. After the last one it has failed.
RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=20), timedelta(hours=1))
#: Older news is not worth a message any more, for example after the feature was switched off.
MAX_AGE = timedelta(hours=24)
#: Much longer than a request can take: the process that was sending has died.
ABANDONED_AFTER = timedelta(minutes=5)
POLL_SECONDS = 30
BATCH = 20
#: Twilio allows 1,600 characters for a whole message.
MAX_TEXT = 500


def _now() -> datetime:
    return datetime.now(timezone.utc)


def render_alert_template(template: str, **values: str) -> str:
    """Fill in {name} placeholders. Not str.format: users write these templates, and its
    format specs (such as a huge padding width) could exhaust the server's memory."""
    return re.sub(r"\{(\w+)\}", lambda match: values.get(match.group(1), match.group(0)), template)


# --- Queueing -----------------------------------------------------------------


async def queue_alert(db: AsyncSession, review: Review) -> Optional[Alert]:
    """Add the alert about a new review to the transaction that saves it, if there is to be one."""
    if (
        not settings.WHATSAPP_NOTIFICATIONS_ENABLED
        or review.google_review_id is not None
        or review.action_status != "WAITING"  # Its reply was approved automatically
        or not is_negative(review)
    ):
        return None
    row = (await db.execute(
        select(WhatsAppSettings).where(WhatsAppSettings.business_id == review.business_id)
    )).scalar_one_or_none()
    if row is None or row.alert_recipient is None:
        return None
    alert = Alert(
        event=EVENT_REVIEW_ADDED,
        business_id=review.business_id,
        recipient_phone=row.alert_recipient,
        alert_state=ALERT_OPEN,
        delivery_status=QUEUED,
        next_attempt_at=_now(),
    )
    review.whatsapp_alerts = [alert]
    return alert


# --- Sending ------------------------------------------------------------------


@dataclass(frozen=True)
class _Message:
    alert_id: int
    attempt: int
    phone: str
    body: str
    variables: Dict[str, str]


async def _update(db: AsyncSession, alert_id: int, *conditions: Any, close: bool = False, **values: Any) -> bool:
    """`updated_at` stays: the workflow uses it to find the conversation that was used last."""
    if close:  # Without a message there is no conversation
        values["alert_state"] = case((Alert.alert_state.in_(OPEN_ALERT_STATES), ALERT_EXPIRED), else_=Alert.alert_state)
    result = await db.execute(
        update(Alert)
        .where(Alert.id == alert_id, *conditions)
        .values(updated_at=Alert.updated_at, **values)
        .execution_options(synchronize_session=False)
    )
    return bool(result.rowcount)


async def deliver(alert_id: int) -> None:
    """Send one queued alert if it is due. Never raises: the review is saved long ago. Calling it
    several times, or in several processes at once, sends one message."""
    if not settings.WHATSAPP_NOTIFICATIONS_ENABLED:
        return
    try:
        async with AsyncSessionLocal() as db:
            message = await _claim(db, alert_id)
        if message is None:
            return
        # No transaction and no connection is held while Twilio answers.
        answer = await whatsapp.dispatch(
            message.phone, message.body, message.variables, status_callback=_callback_url(alert_id))
        async with AsyncSessionLocal() as db:
            await _record(db, message, answer)
            await db.commit()
        logger.info("WhatsApp alert %s, attempt %s: %s (%s)", alert_id, message.attempt, answer.outcome, answer.code or "-")
    except Exception as err:
        # Stays SENDING, then becomes UNKNOWN. The full error could quote the review or the number.
        logger.error("WhatsApp alert %s could not be processed: %s", alert_id, type(err).__name__)


async def _claim(db: AsyncSession, alert_id: int) -> Optional[_Message]:
    """Make this process the only one that sends it."""
    now = _now()
    alert = (await db.execute(
        select(Alert)
        .where(Alert.id == alert_id, Alert.delivery_status == QUEUED, Alert.next_attempt_at <= now)
        .options(selectinload(Alert.review).selectinload(Review.location))
        .with_for_update(skip_locked=True)
    )).scalar_one_or_none()
    if alert is None:
        return None
    row = (await db.execute(
        select(WhatsAppSettings, User.is_active)
        .join(Business, Business.id == WhatsAppSettings.business_id)
        .join(User, User.id == Business.user_id)
        .where(WhatsAppSettings.business_id == alert.business_id)
    )).one_or_none()
    too_old = await db.scalar(select(func.count()).select_from(Alert).where(Alert.id == alert_id, Alert.created_at < now - MAX_AGE))
    reason = "TOO_OLD" if too_old else await _reason_not_to_send(db, alert, *(row or (None, False)))
    if reason:
        await _update(db, alert_id, close=True, delivery_status=CANCELLED, error_code=reason, next_attempt_at=None)
        await db.commit()
        logger.info("WhatsApp alert %s not sent: %s", alert_id, reason)
        return None
    message = _compose(alert, row[0])
    await _update(db, alert_id, delivery_status=SENDING, attempts=message.attempt, last_attempt_at=now, next_attempt_at=None)
    await db.commit()
    return message


async def _reason_not_to_send(
    db: AsyncSession, alert: Alert, row: Optional[WhatsAppSettings], is_active: bool
) -> Optional[str]:
    """What may have changed since the review was saved."""
    review = alert.review
    if review.google_review_id is not None:
        return "NOT_MANUAL"
    if alert.alert_state != ALERT_OPEN or review.action_status != "WAITING":
        return "ALREADY_HANDLED"
    if not is_negative(review):
        return "NOT_NEGATIVE"
    if row is None or not is_active or row.alert_recipient != alert.recipient_phone:
        return "OPTED_OUT"
    if await access_problem(db, review.business_id, review.location_id) is not None:
        return "NOT_IN_PLAN"
    return None


def _compose(alert: Alert, row: WhatsAppSettings) -> _Message:
    def short(text: str) -> str:
        text = " ".join(text.split())  # WhatsApp refuses line breaks in variables
        return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1].rstrip() + "…"

    review = alert.review
    location, customer, rating = review.location.name, short(review.reviewer_name), str(review.rating)
    text, reply = short(review.text) or "No review text", short(review.ai_draft) or "No suggestion"
    body = render_alert_template(
        row.alert_template or (
            "🚨 TICKREPLY URGENT REVIEW ALERT 🚨\nLocation: {location}\nCustomer: {customer}\n"
            "Rating: {rating}/5\nReview: \"{review_text}\"\nSuggested reply: {ai_reply}"
        ),
        location=location, customer=customer, rating=rating, review_text=text, ai_reply=reply,
    )
    # Used if an approved template is configured. No internal id is in the visible message.
    variables = {"1": location, "2": customer, "3": rating, "4": text, "5": reply}
    return _Message(alert.id, alert.attempts + 1, alert.recipient_phone, body, variables)


async def _record(db: AsyncSession, message: _Message, answer: whatsapp.Dispatch) -> None:
    """Twilio's report may have been faster than its answer; it then is the newer state."""
    values: Dict[str, Any] = {"error_code": answer.code, "delivery_status": UNKNOWN}
    close = False
    if answer.outcome == whatsapp.OUTCOME_ACCEPTED:
        await _update(
            db, message.alert_id,
            twilio_message_sid=func.coalesce(Alert.twilio_message_sid, answer.sid), sent_at=func.coalesce(Alert.sent_at, _now()),
        )
        values["delivery_status"] = ACCEPTED
    elif answer.outcome == whatsapp.OUTCOME_NOT_SENT and message.attempt <= len(RETRY_DELAYS):
        values.update(delivery_status=QUEUED, next_attempt_at=_now() + RETRY_DELAYS[message.attempt - 1])
    elif answer.outcome in (whatsapp.OUTCOME_NOT_SENT, whatsapp.OUTCOME_REJECTED):
        values["delivery_status"], close = FAILED, True
    await _update(
        db, message.alert_id, Alert.delivery_status == SENDING, Alert.attempts == message.attempt, close=close, **values)


# --- Twilio's reports ------------------------------------------------------------


def _callback_url(alert_id: int) -> Optional[str]:
    """Where Twilio reports what became of the message. The id also identifies one whose answer
    got lost. Twilio signs the address, so nobody else can use it."""
    url = (settings.TWILIO_STATUS_CALLBACK_URL or "").strip()
    return f"{url}?alert={alert_id}" if url else None


async def record_report(db: AsyncSession, alert_id: int, message_sid: str, status: str, code: Optional[str]) -> bool:
    """Reports arrive repeatedly and in any order. A delivered message stays delivered."""
    known = Alert.twilio_message_sid.is_(None) | (Alert.twilio_message_sid == message_sid)
    common = {"twilio_message_sid": message_sid, "sent_at": func.coalesce(Alert.sent_at, _now())}
    if status in ("delivered", "read"):
        return await _update(
            db, alert_id, known, delivery_status=DELIVERED, error_code=None, next_attempt_at=None,
            delivered_at=func.coalesce(Alert.delivered_at, _now()), **common)
    if status in ("failed", "undelivered"):
        return await _update(
            db, alert_id, known, Alert.delivery_status != DELIVERED, close=True, delivery_status=FAILED,
            error_code=(code or "UNDELIVERED")[:40], next_attempt_at=None, **common)
    if status in ("queued", "accepted", "sending", "sent"):
        return await _update(
            db, alert_id, known, Alert.delivery_status.in_((SENDING, UNKNOWN)), delivery_status=ACCEPTED, error_code=None, **common)
    return False


# --- What has to be tried again --------------------------------------------------


async def deliver_due() -> None:
    if not settings.WHATSAPP_NOTIFICATIONS_ENABLED:
        return
    now = _now()
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Alert)
            .where(Alert.delivery_status == SENDING, Alert.last_attempt_at < now - ABANDONED_AFTER)
            .values(updated_at=Alert.updated_at, delivery_status=UNKNOWN, error_code="INTERRUPTED")
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        due = list((await db.execute(
            select(Alert.id)
            .where(Alert.delivery_status == QUEUED, Alert.next_attempt_at <= now)
            .order_by(Alert.next_attempt_at)
            .limit(BATCH)
        )).scalars())
    for alert_id in due:
        await deliver(alert_id)


async def run() -> None:
    """Runs in every backend process while alerts are switched on."""
    while True:
        try:
            await deliver_due()
        except Exception as err:
            logger.error("WhatsApp alerts could not be checked: %s", type(err).__name__)
        await asyncio.sleep(POLL_SECONDS)

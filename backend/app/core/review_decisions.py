"""Approving, editing or skipping a reply: one set of rules for the dashboard, bulk actions and WhatsApp.

A decision only changes what the user decided. What Google confirmed (google_reply_*) and when
TickReply last tried to publish (google_posting_attempted_at, _error, _user_id) are never written
here. While a reply is being published, or is published, the decision behind it is final.
Repeating a decision changes nothing.

Load the review with `with_for_update()` first, so that two decisions cannot interleave.
"""
from typing import Iterable, Literal, Optional

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review import Review
from app.models.whatsapp_alert import ALERT_EXPIRED, OPEN_ALERT_STATES, WhatsAppReviewAlert

Action = Literal["YES", "EDIT", "SKIP"]
#: Google's limit for a reply. It counts UTF-8 bytes, not characters.
MAX_REPLY_BYTES = 4096

#: action -> (action_status, reply_status)
_DECIDED = {"YES": ("APPROVED", "Approved"), "EDIT": ("EDITED", "Edited"), "SKIP": ("SKIPPED", "Skipped")}


class AlreadyPublished(Exception):
    """The reply is at Google, or on its way there."""


class NoReplyText(Exception):
    """There is nothing to approve."""


class ReplyTooLong(Exception):
    """The text has more UTF-8 bytes than MAX_REPLY_BYTES."""


def fits(text: str) -> bool:
    return len(text.encode("utf-8")) <= MAX_REPLY_BYTES


def is_final(review: Review) -> bool:
    """A reply we sent. One that Google rejected is not public, so it can be replaced."""
    return review.google_posting_status == "PENDING" or (
        review.google_posting_status == "POSTED" and review.google_reply_state != "REJECTED"
    )


def _is_repeated(review: Review, action: Action, text: str) -> bool:
    if action == "SKIP":
        return review.action_status == "SKIPPED"
    if not text:
        # "Approve" without a text must not replace the user's own approved words with the draft.
        return review.action_status in ("APPROVED", "EDITED") and bool(review.final_reply_text)
    return review.action_status == _DECIDED[action][0] and review.final_reply_text == text


def decide(review: Review, action: Action, text: Optional[str] = None) -> bool:
    """Record the decision; False if it already was the current one. Publishes nothing."""
    text = (text or "").strip()
    repeated = _is_repeated(review, action, text)
    if is_final(review):
        if repeated:
            return False
        raise AlreadyPublished()
    # After a failed or rejected publication, deciding the same again is a new attempt.
    if repeated and review.google_posting_status not in ("FAILED", "POSTED"):
        return False

    if action != "SKIP":
        reply = text or (review.ai_draft or "").strip()
        if not reply:
            raise NoReplyText()
        if not fits(reply):
            raise ReplyTooLong()
        review.final_reply_text = reply
    review.user_action = action
    review.action_status, review.reply_status = _DECIDED[action]
    review.google_posting_status = "NOT_CONNECTED"
    return True


def start_edit(review: Review) -> None:
    """The user chose EDIT on WhatsApp and will send the text next."""
    if is_final(review):
        raise AlreadyPublished()
    review.user_action = "EDIT"
    review.action_status = "EDITING"
    review.reply_status = "Editing"
    review.google_posting_status = "NOT_CONNECTED"


async def close_alerts(db: AsyncSession, review_ids: Iterable[int]) -> None:
    """Decided in the dashboard: a late button press on WhatsApp must not change it any more."""
    ids = list(review_ids)
    if ids:
        await db.execute(
            update(WhatsAppReviewAlert)
            .where(WhatsAppReviewAlert.review_id.in_(ids), WhatsAppReviewAlert.alert_state.in_(OPEN_ALERT_STATES))
            .values(alert_state=ALERT_EXPIRED)
            .execution_options(synchronize_session=False)
        )

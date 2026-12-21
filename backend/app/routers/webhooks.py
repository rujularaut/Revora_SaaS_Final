"""Inbound Twilio webhooks: messages from users, and reports about messages we sent.

Both endpoints are intentionally unauthenticated
at the HTTP layer because Twilio cannot send a bearer token; authenticity comes from
the ``X-Twilio-Signature`` check instead, before anything is parsed further or stored.

Every recognised-but-unactionable message returns 200 with an empty TwiML body. Each
message is applied once: its id is stored in the same transaction as its effect. Only if
that transaction failed is the answer a 500, because delivering it again is then safe.
"""
import logging
from typing import Dict, Optional
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app.core.config import settings
from app.core import whatsapp_outbox
from app.core.database import AsyncSessionLocal
from app.core.rate_limit import enforce
from app.core.twilio_security import (
    get_validation_token,
    is_valid_twilio_signature,
    should_validate_signature,
)
from app.core.whatsapp import normalize_phone_number, send_whatsapp_alert
from app.core.whatsapp_workflow import (
    KIND_DUPLICATE,
    InboundOutcome,
    handle_incoming_message,
    is_first_delivery,
    parse_incoming,
)

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])

logger = logging.getLogger(__name__)

#: Empty TwiML: we reply out-of-band via the Messages API so the webhook returns fast.
_EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'

#: A WhatsApp message has at most 4,096 characters. Read before the sender is known.
MAX_BODY_BYTES = 64 * 1024


def _empty_twiml(status_code: int = 200) -> Response:
    return Response(content=_EMPTY_TWIML, media_type="text/xml", status_code=status_code)


async def _read_form(request: Request) -> Optional[Dict[str, str]]:
    """The URL-encoded fields Twilio posts, or None if this cannot come from Twilio."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            return None
    try:
        return dict(parse_qsl(body.decode("utf-8"), keep_blank_values=True, max_num_fields=200))
    except ValueError:
        return None


@router.post("/twilio/whatsapp")
async def twilio_whatsapp_inbound(request: Request):
    """Handle an inbound WhatsApp message (quick replies and free text)."""
    params = await _read_form(request)
    if params is None:
        return Response(content="unreadable request", status_code=400)

    incoming = parse_incoming(params)
    message_sid = incoming.get("message_sid")
    if should_validate_signature():
        # Twilio signs the address it was told to call, which a proxy may have changed.
        url = (settings.TWILIO_WEBHOOK_URL or "").strip() or str(request.url)
        if not is_valid_twilio_signature(
            url, params, request.headers.get("x-twilio-signature"), get_validation_token()
        ):
            logger.warning("Rejected WhatsApp webhook: invalid X-Twilio-Signature.")
            return Response(content="invalid signature", status_code=403)
        if not message_sid or len(message_sid) > 64:
            return Response(content="missing message id", status_code=400)

    try:
        async with AsyncSessionLocal() as db:
            if message_sid and not await is_first_delivery(db, message_sid[:64]):
                outcome = InboundOutcome(kind=KIND_DUPLICATE, reason="already_processed")
            else:
                outcome = await handle_incoming_message(db, incoming)
            await db.commit()
    except Exception as err:
        # Only the type: database errors can quote the sender or the text.
        logger.error("WhatsApp webhook failed while applying the inbound action: %s", type(err).__name__)
        return _empty_twiml(500)

    logger.info("WhatsApp webhook handled: %s", outcome.as_log_fields())

    if outcome.reply_text and settings.WHATSAPP_NOTIFICATIONS_ENABLED:
        sender = normalize_phone_number(incoming.get("from"))
        try:
            # Two bots answering each other would otherwise never stop.
            await enforce(("whatsapp-answer", sender or "", 30, 3600))
        except HTTPException:
            return _empty_twiml()
        # Best effort: a failure to confirm must not change the stored state, and it is
        # logged by send_whatsapp_alert with masked numbers only.
        await send_whatsapp_alert(
            recipient_phone=sender or "",
            message_body=outcome.reply_text,
            # Plain text: the user just wrote, and the alert template cannot carry this.
            content_sid="",
        )

    return _empty_twiml()


@router.post("/twilio/whatsapp/status")
async def twilio_message_status(request: Request):
    """Twilio reports what became of an alert: see whatsapp_outbox.record_report."""
    params = await _read_form(request)
    if params is None:
        return Response(content="unreadable request", status_code=400)
    if should_validate_signature():
        configured = (settings.TWILIO_STATUS_CALLBACK_URL or "").strip()
        url = f"{configured}?{request.url.query}" if configured else str(request.url)
        if not is_valid_twilio_signature(
            url, params, request.headers.get("x-twilio-signature"), get_validation_token()
        ):
            logger.warning("Rejected WhatsApp status report: invalid X-Twilio-Signature.")
            return Response(content="invalid signature", status_code=403)

    alert, message_sid = request.query_params.get("alert", ""), params.get("MessageSid") or ""
    status = (params.get("MessageStatus") or "").lower()
    if not (alert.isascii() and alert.isdigit() and int(alert) < 2**31 and 0 < len(message_sid) <= 64):
        return Response(content="unknown message", status_code=400)
    try:
        async with AsyncSessionLocal() as db:
            changed = await whatsapp_outbox.record_report(db, int(alert), message_sid, status, params.get("ErrorCode"))
            await db.commit()
    except Exception as err:
        logger.error("WhatsApp status report could not be stored: %s", type(err).__name__)
        return Response(status_code=500)  # Twilio may repeat it
    if changed:
        logger.info("WhatsApp alert %s was reported as %s", alert, status)
    return Response(status_code=204)

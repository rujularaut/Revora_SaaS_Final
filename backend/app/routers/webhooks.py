"""Inbound Twilio webhooks.

Only the WhatsApp inbound endpoint is exposed here. It is intentionally unauthenticated
at the HTTP layer because Twilio cannot send a bearer token; authenticity comes from
the ``X-Twilio-Signature`` check instead.

This router never raises for business reasons: Twilio retries aggressively on any
non-2xx response, so every recognised-but-unactionable message returns 200 with an
empty TwiML body. A failed signature check is the one case that returns 403.
"""
import json
import logging
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.core.database import AsyncSessionLocal
from app.core.twilio_security import (
    get_validation_token,
    is_valid_twilio_signature,
    should_validate_signature,
)
from app.core.whatsapp import send_whatsapp_alert
from app.core.whatsapp_workflow import handle_incoming_message, parse_incoming

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])

logger = logging.getLogger(__name__)

#: Empty TwiML: we reply out-of-band via the Messages API so the webhook returns fast.
_EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


def _empty_twiml() -> Response:
    return Response(content=_EMPTY_TWIML, media_type="text/xml", status_code=200)


async def _read_form(request: Request) -> Dict[str, Any]:
    """Read the Twilio payload as a flat dict of strings.

    Twilio posts ``application/x-www-form-urlencoded``. JSON is accepted as well so the
    endpoint can be driven from a local script without a form encoder.
    """
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            payload = await request.json()
        except (json.JSONDecodeError, ValueError):
            return {}
        if isinstance(payload, dict):
            return {str(k): ("" if v is None else str(v)) for k, v in payload.items()}
        return {}

    form = await request.form()
    return {str(key): ("" if value is None else str(value)) for key, value in form.items()}


@router.post("/twilio/whatsapp")
async def twilio_whatsapp_inbound(request: Request):
    """Handle an inbound WhatsApp message (quick replies and free text)."""
    params = await _read_form(request)

    if should_validate_signature():
        signature = request.headers.get("x-twilio-signature") or request.headers.get(
            "X-Twilio-Signature"
        )
        # Behind ngrok the public URL differs from the local one, so the configured
        # webhook URL must match what Twilio was told to call.
        url = str(request.url)
        if not is_valid_twilio_signature(url, params, signature, get_validation_token()):
            logger.warning("Rejected WhatsApp webhook: invalid X-Twilio-Signature.")
            return Response(content="invalid signature", status_code=403)

    incoming = parse_incoming(params)

    try:
        async with AsyncSessionLocal() as db:
            outcome = await handle_incoming_message(db, incoming)
            if outcome.handled:
                await db.commit()
            else:
                await db.rollback()
    except Exception:
        # Never leak an internal error to Twilio (it would retry) and never log the
        # sender, the body or the review text here.
        logger.exception("WhatsApp webhook failed while applying the inbound action.")
        return _empty_twiml()

    logger.info("WhatsApp webhook handled: %s", outcome.as_log_fields())

    if outcome.reply_text:
        # Best effort: a failure to confirm must not change the stored state, and it is
        # logged by send_whatsapp_alert with masked numbers only.
        await send_whatsapp_alert(
            recipient_phone=incoming.get("from") or "",
            message_body=outcome.reply_text,
            # Plain text: the user just wrote, and the alert template cannot carry this.
            content_sid="",
        )

    return _empty_twiml()
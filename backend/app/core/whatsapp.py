"""Twilio WhatsApp alert dispatcher.

Guardrails for this module:

* Credentials come exclusively from the Pydantic settings (``backend/.env``).
  Nothing is read from a CWD-relative file, so behaviour cannot silently change
  with the process working directory.
* All network I/O is asynchronous (``httpx.AsyncClient``); no blocking urllib
  call is made on the event loop.
* Recipient numbers are normalized to strict E.164 and validated *before* any
  request is made. Invalid input and placeholders are rejected, never dialed.
* Logs never contain full recipient numbers, message bodies or OTP codes.
* Every result uses the same shape::

      {"status", "provider", "detail", "sid", "recipient"}

  ``status`` is ``"sent"`` (Twilio accepted the message), ``"error"`` (the request
  failed or was rejected) or ``"warning"`` (simulator - Twilio is not configured).
  A ``"warning"`` result is never a successful delivery.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TWILIO_API_BASE = "https://api.twilio.com/2010-04-01/Accounts"

#: Timeout applied to the Twilio API request (seconds).
REQUEST_TIMEOUT_SECONDS = 12.0

#: Strict E.164: '+' followed by 8-15 digits whose first digit is non-zero.
E164_PATTERN = re.compile(r"^\+[1-9]\d{7,14}$")

#: Fragments that mark a number as an unfilled placeholder or a redaction.
PLACEHOLDER_MARKERS = ("xxx", "your-number", "your_number", "yournumber", "example", "....")

#: Failures before the request was sent. After any other one it may have been processed.
NOT_SENT_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)

OUTCOME_ACCEPTED = "accepted"  # Twilio took the message. It is not delivered yet.
OUTCOME_REJECTED = "rejected"  # Not sent, and trying again would not help.
OUTCOME_NOT_SENT = "not_sent"  # Certainly not sent; trying again is safe.
OUTCOME_UNKNOWN = "unknown"  # Possibly sent; trying again could send it twice.


@dataclass(frozen=True)
class Dispatch:
    outcome: str
    code: Optional[str]  # Safe to store and log
    result: Dict[str, Any]  # What send_whatsapp_alert returns

    @property
    def sid(self) -> Optional[str]:
        return self.result["sid"]


_SIMULATOR_DETAIL = (
    "Twilio credentials are not configured, so no WhatsApp message was sent. "
    "Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN in backend/.env to enable live alerts."
)

_INVALID_RECIPIENT_DETAIL = (
    "No message was sent: the recipient is not a valid phone number. "
    "Provide an E.164 number such as +919876543210."
)

_NO_SENDER_DETAIL = (
    "No message was sent: no WhatsApp sender is configured. Set TWILIO_WHATSAPP_NUMBER "
    "or TWILIO_MESSAGING_SERVICE_SID in backend/.env."
)


def mask_phone(phone: Optional[str]) -> str:
    """Return a log-safe rendering of a phone number (last two digits only)."""
    if not phone:
        return "<none>"
    digits = re.sub(r"\D", "", str(phone))
    if len(digits) <= 2:
        return "*" * len(digits) or "<none>"
    return f"{'*' * (len(digits) - 2)}{digits[-2:]}"


def normalize_phone_number(raw: Optional[str]) -> Optional[str]:
    """Normalize free-form phone input to strict E.164, or ``None`` when unusable.

    Accepts spaces, dashes, parentheses, an optional ``whatsapp:``/``tel:`` prefix
    and a leading ``00`` international prefix. Rejects placeholders such as
    ``+91 98xxx 12345`` and anything that is not ``+`` followed by 8-15 digits
    whose first digit is non-zero.
    """
    if raw is None:
        return None

    candidate = str(raw).strip()
    if not candidate:
        return None

    lowered = candidate.lower()
    for prefix in ("whatsapp:", "tel:"):
        if lowered.startswith(prefix):
            candidate = candidate[len(prefix):].strip()
            lowered = candidate.lower()

    if any(marker in lowered for marker in PLACEHOLDER_MARKERS):
        return None

    digits = re.sub(r"[^\d+]", "", candidate)
    if not digits:
        return None

    if digits.startswith("+"):
        # A '+' is only meaningful as the leading character.
        digits = "+" + digits[1:].replace("+", "")
    else:
        digits = digits.replace("+", "")
        if digits.startswith("00"):
            digits = digits[2:]
        digits = f"+{digits}"

    return digits if E164_PATTERN.match(digits) else None


def _twilio_credentials() -> Tuple[str, str]:
    """Return the configured Twilio account SID and auth token (never logged)."""
    return (
        (settings.TWILIO_ACCOUNT_SID or "").strip(),
        (settings.TWILIO_AUTH_TOKEN or "").strip(),
    )


def _whatsapp_sender() -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (whatsapp_from, messaging_service_sid, content_sid) from settings."""
    sender = (settings.TWILIO_WHATSAPP_NUMBER or "").strip() or None
    if sender and not sender.lower().startswith("whatsapp:"):
        sender = f"whatsapp:{sender}"
    service_sid = (settings.TWILIO_MESSAGING_SERVICE_SID or "").strip() or None
    content_sid = (settings.TWILIO_CONTENT_SID or "").strip() or None
    return sender, service_sid, content_sid


def _sender_label() -> str:
    """Describe the configured sender for diagnostics.

    Never returns a hardcoded sandbox number: when nothing is configured the text
    stays generic instead of advertising a sender this account may not own.
    """
    sender, service_sid, _ = _whatsapp_sender()
    if sender:
        return sender[len("whatsapp:"):]
    if service_sid:
        return "your Twilio Messaging Service sender"
    return "your configured WhatsApp sender"


def _build_client() -> httpx.AsyncClient:
    """Create the async HTTP client used for Twilio calls (overridable in tests)."""
    return httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS)


def _build_payload(
    to_number: str,
    message_body: str,
    content_variables: Optional[Dict[str, str]] = None,
    content_sid: Optional[str] = None,
) -> Dict[str, str]:
    """Build the Twilio Messages payload.

    ``ContentSid`` is only referenced when the operator configured one, and
    ``ContentVariables`` are only sent when the caller supplies them explicitly -
    we never invent variables for an unknown template. Without a configured
    template the plain free-form ``Body`` is used, which is what the Twilio
    sandbox expects for testing.

    ``content_sid`` overrides the configured review-alert template; an empty string
    means "no template", so the free-form body is sent.
    """
    sender, service_sid, default_content_sid = _whatsapp_sender()
    if content_sid is None:
        content_sid = default_content_sid

    payload: Dict[str, str] = {"To": f"whatsapp:{to_number}"}
    if service_sid:
        payload["MessagingServiceSid"] = service_sid
    else:
        payload["From"] = sender or ""

    if content_sid:
        payload["ContentSid"] = content_sid
        if content_variables:
            payload["ContentVariables"] = json.dumps(content_variables)
    else:
        payload["Body"] = message_body
    return payload


def _parse_twilio_error(response: httpx.Response) -> Tuple[Optional[str], str]:
    """Extract the Twilio error code and message from a failed response."""
    try:
        body: Any = response.json()
    except Exception:
        body = None
    if isinstance(body, dict):
        code = body.get("code")
        message = body.get("message")
        return (str(code) if code is not None else None, str(message) if message else "")
    return None, (response.text or "").strip()[:300]


def _error_detail(code: Optional[str], message: str) -> str:
    """Translate a Twilio failure into a clear, non-secret diagnostic."""
    lowered = (message or "").lower()
    if code == "21654" or "contentsid" in lowered or "24 hour" in lowered:
        return (
            "Twilio error 21654: WhatsApp refused this free-form message. An approved "
            "WhatsApp template (configure TWILIO_CONTENT_SID) or an active 24-hour WhatsApp "
            f"conversation with {_sender_label()} is required. For the Twilio sandbox, send "
            "the sandbox join code from the recipient's WhatsApp first."
        )
    if code == "21211" or "not a valid phone number" in lowered:
        return (
            "Twilio error 21211: the destination number is not a valid phone number. "
            "Use a full E.164 number such as +919876543210."
        )
    if code == "21614":
        return "Twilio error 21614: the destination number is not a valid WhatsApp mobile number."
    if code in ("63007", "63016") or "not a whatsapp" in lowered or "no whatsapp" in lowered:
        return (
            f"Twilio error {code or '63007'}: the configured sender is not an approved "
            "WhatsApp sender on this account. Verify TWILIO_WHATSAPP_NUMBER or configure "
            "TWILIO_MESSAGING_SERVICE_SID in backend/.env."
        )
    if code == "21606" or ("from" in lowered and "not a valid" in lowered):
        return (
            f"Twilio error {code or '21606'}: the configured sender ({_sender_label()}) "
            "cannot send this message."
        )
    if code in ("20003", "20005") or "authenticate" in lowered:
        return (
            "Twilio authentication failed. Check TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN "
            "in backend/.env."
        )
    return f"Twilio error ({code or 'unknown'}): {message or 'the request was rejected.'}"


def _result(
    status: str,
    provider: str,
    detail: Optional[str] = None,
    sid: Optional[str] = None,
    recipient: Optional[str] = None,
) -> Dict[str, Any]:
    """Build the stable result structure shared by every code path."""
    return {
        "status": status,
        "provider": provider,
        "detail": detail,
        "sid": sid,
        "recipient": recipient,
    }


async def send_whatsapp_alert(
    recipient_phone: str,
    message_body: str,
    content_variables: Optional[Dict[str, str]] = None,
    content_sid: Optional[str] = None,
) -> Dict[str, Any]:
    """Dispatch a WhatsApp message through Twilio.

    Returns ``{status, provider, detail, sid, recipient}``. Provider and transport
    problems are reported in the result instead of raising, so callers keep their
    own transaction semantics. A ``"warning"`` (simulator) result means nothing was
    sent, and is never reported as a success. ``content_sid`` is described in
    ``_build_payload``.
    """
    return (await dispatch(recipient_phone, message_body, content_variables, content_sid)).result


async def dispatch(
    recipient_phone: str,
    message_body: str,
    content_variables: Optional[Dict[str, str]] = None,
    content_sid: Optional[str] = None,
    status_callback: Optional[str] = None,
) -> Dispatch:
    """One attempt. Unlike ``send_whatsapp_alert`` it tells whether another one would be safe."""
    to_number = normalize_phone_number(recipient_phone)
    if not to_number:
        logger.warning(
            "WhatsApp alert skipped: recipient is missing, invalid or a placeholder (%s).",
            mask_phone(recipient_phone),
        )
        return Dispatch(OUTCOME_REJECTED, "INVALID_RECIPIENT", _result("error", "validation", detail=_INVALID_RECIPIENT_DETAIL))

    account_sid, auth_token = _twilio_credentials()
    if not (len(account_sid) > 10 and len(auth_token) > 10):
        logger.info(
            "WhatsApp alert not sent: Twilio credentials are not configured (recipient %s).",
            mask_phone(to_number),
        )
        return Dispatch(
            OUTCOME_REJECTED, "NOT_CONFIGURED",
            _result("warning", "simulator_fallback", detail=_SIMULATOR_DETAIL, recipient=to_number))

    sender, service_sid, _content_sid = _whatsapp_sender()
    if not sender and not service_sid:
        logger.error("WhatsApp alert not sent: no Twilio WhatsApp sender is configured.")
        return Dispatch(
            OUTCOME_REJECTED, "NOT_CONFIGURED",
            _result("error", "twilio_live", detail=_NO_SENDER_DETAIL, recipient=to_number))

    payload = _build_payload(to_number, message_body, content_variables, content_sid)
    if status_callback:
        payload["StatusCallback"] = status_callback
    url = f"{TWILIO_API_BASE}/{account_sid}/Messages.json"

    try:
        async with _build_client() as client:
            response = await client.post(url, data=payload, auth=(account_sid, auth_token))
    except httpx.HTTPError as err:
        logger.error("Twilio WhatsApp request failed: %s", type(err).__name__)
        not_sent = isinstance(err, NOT_SENT_ERRORS)
        return Dispatch(
            OUTCOME_NOT_SENT if not_sent else OUTCOME_UNKNOWN,
            "UNREACHABLE" if not_sent else "NO_ANSWER",
            _result(
                "error",
                "twilio_live",
                detail="Could not reach Twilio to send the WhatsApp alert. Please try again.",
                recipient=to_number,
            ),
        )
    except Exception as err:  # defensive: dispatch must never raise into a caller
        logger.error("Unexpected WhatsApp dispatch failure: %s", type(err).__name__)
        return Dispatch(OUTCOME_UNKNOWN, "UNEXPECTED", _result(
            "error",
            "twilio_live",
            detail="Unexpected error while sending the WhatsApp alert.",
            recipient=to_number,
        ))

    if response.status_code >= 400:
        code, message = _parse_twilio_error(response)
        logger.error(
            "Twilio rejected the WhatsApp alert (HTTP %s, code %s).",
            response.status_code,
            code or "n/a",
        )
        if response.status_code == 429:
            outcome = OUTCOME_NOT_SENT
        else:
            # A 5xx says nothing about how far Twilio got.
            outcome = OUTCOME_REJECTED if response.status_code < 500 else OUTCOME_UNKNOWN
        return Dispatch(outcome, (code or f"HTTP_{response.status_code}")[:40], _result(
            "error",
            "twilio_live",
            detail=_error_detail(code, message),
            recipient=to_number,
        ))

    try:
        body: Any = response.json()
    except Exception:
        body = None
    if not isinstance(body, dict):
        body = {}

    provider_status = str(body.get("status") or "").lower()
    if provider_status in ("failed", "undelivered"):
        logger.error("Twilio reported the WhatsApp alert as %s.", provider_status)
        return Dispatch(OUTCOME_REJECTED, str(body.get("error_code") or provider_status.upper())[:40], _result(
            "error",
            "twilio_live",
            detail=f"Twilio reported the WhatsApp message as {provider_status}.",
            sid=body.get("sid"),
            recipient=to_number,
        ))

    logger.info(
        "Twilio accepted the WhatsApp alert (sid %s, provider status %s, recipient %s).",
        body.get("sid") or "n/a",
        provider_status or "accepted",
        mask_phone(to_number),
    )
    result = _result(
        "sent",
        "twilio_live",
        detail=f"Twilio accepted the WhatsApp message (status: {provider_status or 'accepted'}).",
        sid=body.get("sid"),
        recipient=to_number,
    )
    # Without an id it is no confirmation that Twilio has the message.
    return Dispatch(OUTCOME_ACCEPTED, None, result) if result["sid"] else Dispatch(OUTCOME_UNKNOWN, "NO_MESSAGE_ID", result)

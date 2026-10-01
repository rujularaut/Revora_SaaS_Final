"""
Revora SaaS - Razorpay integration helpers (Phase 1).

A thin, plug-and-play wrapper around the official Razorpay Python SDK so that no
other module has to touch gateway credentials directly. It follows the same
conventions as `app.core.ai` / `app.core.whatsapp`:

- credentials come from `app.core.config.settings` (`RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET`)
- the SDK is imported lazily, so the API still boots (and reports
  `RAZORPAY_NOT_CONFIGURED`) when the package or credentials are missing
- secret material never leaves the server

Phase 1 scope: one-time INR orders + checkout signature verification.
Webhooks, refunds and recurring subscriptions are intentionally out of scope.
"""

import logging
from typing import Any, Dict, Optional, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)


class RazorpayError(Exception):
    """Base error for any Razorpay integration failure."""


class RazorpayNotConfiguredError(RazorpayError):
    """Raised when RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are missing."""


class RazorpaySDKUnavailableError(RazorpayError):
    """Raised when the official `razorpay` package is not installed."""


def _load_razorpay():
    """Import the Razorpay SDK lazily so a missing package cannot break app startup."""
    try:
        import razorpay
    except ImportError as exc:
        raise RazorpaySDKUnavailableError(
            "The official `razorpay` package is not installed. "
            "Run `pip install -r requirements.txt` inside backend/."
        ) from exc
    return razorpay


def razorpay_credentials() -> Tuple[str, str]:
    """Return the configured (key_id, key_secret) pair, stripped of whitespace."""
    key_id = (settings.RAZORPAY_KEY_ID or "").strip()
    key_secret = (settings.RAZORPAY_KEY_SECRET or "").strip()
    return key_id, key_secret


def is_razorpay_configured() -> bool:
    key_id, key_secret = razorpay_credentials()
    return bool(key_id and key_secret)


def get_razorpay_key_id() -> str:
    """Public key id that is safe to hand to Razorpay Checkout."""
    key_id, key_secret = razorpay_credentials()
    if not key_id or not key_secret:
        raise RazorpayNotConfiguredError(
            "Razorpay is not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in backend/.env."
        )
    return key_id


def get_razorpay_client():
    """Return an authenticated Razorpay SDK client using server-side credentials only."""
    key_id, key_secret = razorpay_credentials()
    if not key_id or not key_secret:
        raise RazorpayNotConfiguredError(
            "Razorpay is not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in backend/.env."
        )
    razorpay = _load_razorpay()
    return razorpay.Client(auth=(key_id, key_secret))


def create_razorpay_order(
    amount_paise: int,
    receipt: str,
    notes: Optional[Dict[str, Any]] = None,
    currency: str = "INR",
) -> Dict[str, Any]:
    """
    Create a Razorpay order for a server-computed amount.

    `amount_paise` must already be the smallest currency unit (paise for INR) and
    must never be derived from client input.
    """
    if amount_paise <= 0:
        raise RazorpayError("Razorpay order amount must be greater than zero.")

    client = get_razorpay_client()
    payload = {
        "amount": int(amount_paise),
        "currency": currency,
        "receipt": receipt,
        "payment_capture": 1,  # auto-capture once the payment is authorised
        "notes": notes or {},
    }

    try:
        order = client.order.create(data=payload)
    except Exception as exc:
        logger.error("Razorpay order creation failed: %s", exc)
        raise RazorpayError(_sdk_error_message(exc)) from exc

    if not isinstance(order, dict) or not order.get("id"):
        raise RazorpayError("Razorpay did not return an order id.")

    return order


def fetch_razorpay_payment(payment_id: str) -> Optional[Dict[str, Any]]:
    """
    Best-effort lookup of a payment so we can store the real method (card/upi/...).

    Never raises: recording the payment method is informational and must not block
    an otherwise successful verification.
    """
    if not payment_id or not is_razorpay_configured():
        return None
    try:
        client = get_razorpay_client()
        return client.payment.fetch(payment_id)
    except Exception as exc:
        logger.warning("Could not fetch Razorpay payment %s: %s", payment_id, exc)
        return None


def verify_razorpay_signature(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> bool:
    """
    Verify a checkout signature with the SDK's own verification mechanism
    (HMAC-SHA256 of "{order_id}|{payment_id}" keyed with RAZORPAY_KEY_SECRET).

    Returns True/False for the signature verdict. A configuration or transport
    failure raises RazorpayError instead, so callers never mistake an outage for
    a valid payment.
    """
    if not razorpay_order_id or not razorpay_payment_id or not razorpay_signature:
        return False

    razorpay = _load_razorpay()
    client = get_razorpay_client()
    signature_error = getattr(getattr(razorpay, "errors", None), "SignatureVerificationError", None)

    try:
        client.utility.verify_payment_signature(
            {
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_signature": razorpay_signature,
            }
        )
        return True
    except Exception as exc:
        if signature_error is not None and isinstance(exc, signature_error):
            return False
        logger.error("Razorpay signature verification could not be completed: %s", exc)
        raise RazorpayError(f"Could not verify the Razorpay signature: {exc}") from exc


def _sdk_error_message(exc: Exception) -> str:
    """Extract a human-readable message from a Razorpay SDK error."""
    args = getattr(exc, "args", None)
    if args:
        first = args[0]
        if isinstance(first, dict):
            description = first.get("description") or first.get("reason") or first.get("message")
            if description:
                return str(description)
        if first:
            return str(first)
    return str(exc)

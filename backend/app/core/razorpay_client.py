"""
Revora SaaS - Razorpay integration helpers.

A thin, plug-and-play wrapper around the official Razorpay Python SDK so that no
other module has to touch gateway credentials directly. It follows the same
conventions as `app.core.ai` / `app.core.whatsapp`:

- credentials come from `app.core.config.settings` (`RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET`)
- the SDK is imported lazily, so the API still boots (and reports
  `RAZORPAY_NOT_CONFIGURED`) when the package or credentials are missing
- secret material never leaves the server

One-time INR orders, checkout and webhook signatures, and looking up payments. Refunds are made
in the Razorpay Dashboard; recurring subscriptions are not used.
"""

import hashlib
import hmac
import logging
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)

#: Seconds to connect and to wait. The SDK itself would wait forever.
TIMEOUT = (5, 20)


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
        order = client.order.create(data=payload, timeout=TIMEOUT)
    except Exception as exc:
        logger.error("Razorpay order creation failed: %s", type(exc).__name__)
        raise RazorpayError(_sdk_error_message(exc)) from exc

    if not isinstance(order, dict) or not order.get("id"):
        raise RazorpayError("Razorpay did not return an order id.")

    return order


def fetch_razorpay_payment(payment_id: str) -> Optional[Dict[str, Any]]:
    """What Razorpay knows about a payment, or None if it could not be asked. None never means
    that the payment is good."""
    if not payment_id or not is_razorpay_configured():
        return None
    try:
        client = get_razorpay_client()
        payment = client.payment.fetch(payment_id, timeout=TIMEOUT)
        return payment if isinstance(payment, dict) and payment.get("id") == payment_id else None
    except Exception as exc:
        logger.warning("Could not fetch a Razorpay payment: %s", type(exc).__name__)
        return None


def fetch_order_payments(order_id: str) -> List[Dict[str, Any]]:
    """Every attempt to pay this order."""
    client = get_razorpay_client()
    try:
        answer = client.order.payments(order_id, timeout=TIMEOUT)
    except Exception as exc:
        logger.error("Could not fetch the payments of an order: %s", type(exc).__name__)
        raise RazorpayError("The payments could not be fetched.") from exc
    items = answer.get("items") if isinstance(answer, dict) else None
    if not isinstance(items, list):
        raise RazorpayError("Razorpay returned an unexpected answer.")
    return [item for item in items if isinstance(item, dict)]


def fetch_payment_and_dispute(payment_id: str, dispute_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """What Razorpay knows now. Raises unless both answers are about what was asked."""
    client = get_razorpay_client()
    try:
        payment = client.payment.fetch(payment_id, timeout=TIMEOUT)
        dispute = client.dispute.fetch(dispute_id, timeout=TIMEOUT)
    except Exception as exc:
        logger.error("Could not fetch a dispute: %s", type(exc).__name__)
        raise RazorpayError("The dispute could not be fetched.") from exc
    if not (isinstance(payment, dict) and isinstance(dispute, dict) and payment.get("id") == payment_id
            and dispute.get("id") == dispute_id and dispute.get("payment_id") == payment_id):
        raise RazorpayError("Razorpay returned an unexpected answer.")
    return payment, dispute


def is_live_mode() -> bool:
    return razorpay_credentials()[0].startswith("rzp_live_")


def webhook_secret() -> str:
    return (settings.RAZORPAY_WEBHOOK_SECRET or "").strip()


def is_valid_webhook_signature(raw_body: bytes, signature: Optional[str], secret: str) -> bool:
    """HMAC-SHA256 of the body exactly as it was received."""
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return bool(secret) and hmac.compare_digest(expected.encode(), (signature or "").encode())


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
        logger.error("Razorpay signature verification could not be completed: %s", type(exc).__name__)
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

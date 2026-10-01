"""
Revora SaaS - Razorpay Phase 1 smoke test (offline, no network, no real payment).

Verifies the local wiring without touching the Razorpay API:

1. `RAZORPAY_NOT_CONFIGURED` behaviour when credentials are missing
2. the checkout signature verdict: valid signature -> True
3. a tampered signature / payload -> False

Run from backend/:
    venv\\Scripts\\python.exe verify_razorpay.py
"""

import hashlib
import hmac
import sys

from app.core import razorpay_client
from app.core.config import settings

DUMMY_KEY_ID = "rzp_test_revoraoffline"
DUMMY_KEY_SECRET = "offline_test_secret_do_not_use_in_production"
ORDER_ID = "order_Phase1OfflineTest"
PAYMENT_ID = "pay_Phase1OfflineTest"

_failures = []


def check(label: str, condition: bool) -> None:
    status = "[PASS]" if condition else "[FAIL]"
    print(f"{status} {label}")
    if not condition:
        _failures.append(label)


def expected_signature(order_id: str, payment_id: str, secret: str) -> str:
    """The signature Razorpay Checkout returns: HMAC-SHA256 of 'order|payment'."""
    message = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def with_credentials(key_id, key_secret):
    settings.RAZORPAY_KEY_ID = key_id
    settings.RAZORPAY_KEY_SECRET = key_secret


def main() -> int:
    original_key_id = settings.RAZORPAY_KEY_ID
    original_key_secret = settings.RAZORPAY_KEY_SECRET

    try:
        # 1. Missing credentials must be reported clearly, not silently accepted.
        with_credentials(None, None)
        check("is_razorpay_configured() is False without credentials", not razorpay_client.is_razorpay_configured())
        try:
            razorpay_client.get_razorpay_key_id()
            check("missing credentials raise RazorpayNotConfiguredError", False)
        except razorpay_client.RazorpayNotConfiguredError:
            check("missing credentials raise RazorpayNotConfiguredError", True)

        # 2. Signature verification with the SDK's own mechanism (offline maths only).
        with_credentials(DUMMY_KEY_ID, DUMMY_KEY_SECRET)
        check("is_razorpay_configured() is True with credentials", razorpay_client.is_razorpay_configured())
        check("key id is exposed, secret is not used here", razorpay_client.get_razorpay_key_id() == DUMMY_KEY_ID)

        valid_signature = expected_signature(ORDER_ID, PAYMENT_ID, DUMMY_KEY_SECRET)
        check(
            "valid signature verifies",
            razorpay_client.verify_razorpay_signature(ORDER_ID, PAYMENT_ID, valid_signature) is True,
        )

        tampered_signature = "0" * len(valid_signature)
        check(
            "tampered signature is rejected",
            razorpay_client.verify_razorpay_signature(ORDER_ID, PAYMENT_ID, tampered_signature) is False,
        )

        other_payment_signature = expected_signature(ORDER_ID, "pay_SomeoneElse", DUMMY_KEY_SECRET)
        check(
            "signature for a different payment id is rejected",
            razorpay_client.verify_razorpay_signature(ORDER_ID, PAYMENT_ID, other_payment_signature) is False,
        )

        wrong_secret_signature = expected_signature(ORDER_ID, PAYMENT_ID, "a_different_secret")
        check(
            "signature produced with another secret is rejected",
            razorpay_client.verify_razorpay_signature(ORDER_ID, PAYMENT_ID, wrong_secret_signature) is False,
        )

        check(
            "empty signature is rejected without calling the SDK",
            razorpay_client.verify_razorpay_signature(ORDER_ID, PAYMENT_ID, "") is False,
        )

        # 3. Order helper guards against non-positive amounts.
        try:
            razorpay_client.create_razorpay_order(0, "REV-OFFLINE")
            check("zero amount is refused", False)
        except razorpay_client.RazorpayError:
            check("zero amount is refused", True)
    finally:
        with_credentials(original_key_id, original_key_secret)

    if _failures:
        print(f"\n{len(_failures)} check(s) failed.")
        return 1

    print("\nAll Razorpay Phase 1 offline checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

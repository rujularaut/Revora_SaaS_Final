"""Payments, plans, trials, coupons and limits. Razorpay is simulated below its own SDK: no request
leaves this computer. The database is temporary."""
import asyncio
import hashlib
import hmac
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import count

import pytest
import requests
from requests.adapters import BaseAdapter

from tests.conftest import PASSWORD, alembic, session_of, signup_body
from tests.test_google import G1, G2, connect, google, link, start  # noqa: F401

KEY_SECRET, WEBHOOK_SECRET = "test-key-secret", "test-webhook-secret"


def sign(secret, message):
    return hmac.new(secret.encode(), message if isinstance(message, bytes) else message.encode(), hashlib.sha256).hexdigest()


class FakeRazorpay(BaseAdapter):
    """The orders and payments that Razorpay knows, answered over a fake connection."""

    def __init__(self):
        super().__init__()
        self.orders, self.payments, self.disputes, self.requests, self.down = {}, {}, {}, [], False
        self.number = count(1)

    def send(self, request, timeout=None, **_):
        self.requests.append((request.method, request.path_url))
        assert timeout, "every request needs a timeout"
        if self.down:
            raise requests.ConnectionError("Razorpay is down")
        path = request.path_url.removeprefix("/v1/").split("/")
        if request.method == "POST" and path == ["orders"]:
            order = {**json.loads(request.body), "id": f"order_{next(self.number)}", "status": "created"}
            answer = self.orders[order["id"]] = order
        elif path[0] == "orders" and path[2:] == ["payments"]:
            answer = {"items": [p for p in self.payments.values() if p["order_id"] == path[1]]}
        else:
            answer = (self.disputes if path[0] == "disputes" else self.payments)[path[1]]
        response = requests.Response()
        response.status_code, response.request, response.url = 200, request, request.url
        response._content = json.dumps(answer).encode()
        return response

    def close(self):
        pass

    def pay(self, order_id, status="captured", **changes):
        """The customer pays (or tries to); nobody has told TickReply yet."""
        payment_id = changes.pop("id", None) or f"pay_{next(self.number)}"
        self.payments[payment_id] = {
            "id": payment_id, "order_id": order_id, "status": status, "method": "upi", "currency": "INR",
            "amount": self.orders[order_id]["amount"] if order_id in self.orders else 100, "amount_refunded": 0,
            "captured": status == "captured", "created_at": int(time.time()), **changes,
        }
        return self.payments[payment_id]


@pytest.fixture(autouse=True)
def razorpay(client, monkeypatch):
    import razorpay as sdk
    from app.core import razorpay_client
    from app.core.config import settings

    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", KEY_SECRET)
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", WEBHOOK_SECRET)
    fake = FakeRazorpay()

    def build():
        session = requests.Session()
        session.mount("https://", fake)
        return sdk.Client(auth=("rzp_test_key", KEY_SECRET), session=session)
    monkeypatch.setattr(razorpay_client, "get_razorpay_client", build)
    return fake


@pytest.fixture(autouse=True)
def real_limits(clean, sql):
    """The other test files use a roomy trial; here the plans have the limits of the product."""
    sql("UPDATE plans SET locations_limit = 1, reviews_limit = 500 WHERE slug = 'starter'")


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def admin(make_user, sql):
    token = make_user("admin@example.com")
    sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")
    return token


@pytest.fixture
def order(api):
    def run(token, plan="growth", cycle="monthly", coupon=None, status=200):
        response = api("POST", "/billing/razorpay/order", token, json={
            "plan_slug": plan, "billing_cycle": cycle, "coupon_code": coupon})
        assert response.status_code == status, response.text
        return response.json()["order_id"] if status == 200 else response.json()
    return run


@pytest.fixture
def webhook(client):
    number = count(1)

    def run(event, payment=None, dispute=None, event_id=None, secret=WEBHOOK_SECRET, signature=None, raw=None):
        payload = {name: {"entity": entity} for name, entity in (("payment", payment), ("dispute", dispute)) if entity}
        body = raw if raw is not None else json.dumps({"event": event, "payload": payload}).encode()
        headers = {"x-razorpay-signature": signature if signature is not None else sign(secret, body),
                   "x-razorpay-event-id": event_id or f"evt_{next(number)}"}
        return client.post("/api/v1/billing/webhook", content=body, headers=headers)
    return run


@pytest.fixture
def buy(order, razorpay, webhook):
    """A purchase that Razorpay confirms with a webhook."""
    def run(token, *args, **kwargs):
        payment = razorpay.pay(order(token, *args, **kwargs))
        assert webhook("payment.captured", payment).json() == {"status": "paid"}
        return payment
    return run


@pytest.fixture
def plan(api):
    def run(token):
        s = api("GET", "/billing/subscription", token).json()
        return s["plan_slug"], s["kind"], s["has_access"]
    return run


@pytest.fixture
def verify(api):
    def run(token, payment, signature=None):
        return api("POST", "/billing/razorpay/verify", token, json={
            "razorpay_order_id": payment["order_id"], "razorpay_payment_id": payment["id"],
            "razorpay_signature": signature or sign(KEY_SECRET, f"{payment['order_id']}|{payment['id']}")})
    return run


@pytest.fixture
def invoices(api):
    return lambda token: api("GET", "/billing/invoices", token).json()


@pytest.fixture
def end_trial(sql):
    return lambda: sql("UPDATE users SET trial_ends_at = now() - interval '1 minute'")


@pytest.fixture
def pass_days(sql):
    """Time passes for the payments."""
    return lambda days: sql(
        "UPDATE billing_invoices SET period_start = period_start - :d * interval '1 day', paid_at = paid_at - :d * interval '1 day', "
        "period_end = period_end - :d * interval '1 day', created_at = created_at - :d * interval '1 day', "
        "disputed_since = disputed_since - :d * interval '1 day'", d=days)


@pytest.fixture
def add_location(api):
    return lambda token, name="Second": api("POST", "/locations", token, json={"name": name, "address": "Road 1", "city": "Pune"})


@pytest.fixture
def add_review(api):
    def run(token, location=None):
        location = location or api("GET", "/locations", token).json()[0]["id"]
        return api("POST", "/reviews", token, json={
            "location_id": location, "reviewer_name": "Ann", "source": "in_person", "not_from_google": True, "rating": 5, "text": "Good"})
    return run


@pytest.fixture
def coupon(api, admin):
    def run(code="SAVE10", **rules):
        rules = rules if "discount_type" in rules else {"discount_percent": 10, **rules}
        response = api("POST", "/admin/coupons", admin, json={"code": code, "max_uses_per_user": None, **rules})
        assert response.status_code == 200, response.text
        return response.json()
    return run


@pytest.fixture
def quote(api):
    return lambda token, code=None, plan="growth", cycle="monthly": api("POST", "/billing/quote", token, json={
        "plan_slug": plan, "billing_cycle": cycle, "coupon_code": code})


def together(*calls):
    with ThreadPoolExecutor(len(calls)) as pool:
        return [f.result() for f in [pool.submit(call) for call in calls]]


# --- Only Razorpay can say that something was paid ------------------------------------------------


def test_a_confirmed_payment_starts_the_plan(api, user, order, razorpay, webhook, plan, invoices):
    order_id = order(user)
    assert razorpay.orders[order_id]["amount"] == 499900
    assert plan(user) == ("starter", "trial", True) and invoices(user)[0]["state"] == "open"
    assert webhook("payment.captured", razorpay.pay(order_id)).status_code == 200
    assert plan(user) == ("growth", "paid", True)
    [invoice] = invoices(user)
    assert (invoice["state"], invoice["amount"], invoice["has_receipt"]) == ("paid", 4999, True)
    ends = datetime.fromisoformat(api("GET", "/billing/subscription", user).json()["ends_at"])
    assert timedelta(days=29, hours=23) < ends - datetime.now(timezone.utc) <= timedelta(days=30)


def test_browser_alone_cannot_activate(user, order, razorpay, verify, plan, invoices):
    """A valid checkout signature is not enough: Razorpay is asked about the money."""
    order_id = order(user)
    for status, result in (("authorized", "pending"), ("failed", "failed"), ("created", "failed")):
        assert verify(user, razorpay.pay(order_id, status, id="pay_x")).json()["result"] == result
        assert plan(user) == ("starter", "trial", True)
    assert invoices(user)[0]["has_receipt"] is False
    razorpay.pay(order_id, id="pay_x")
    assert verify(user, razorpay.payments["pay_x"]).json()["result"] == "active"
    assert plan(user) == ("growth", "paid", True)


def test_unreachable_razorpay_is_not_a_payment(api, user, order, razorpay, verify, plan, invoices):
    payment = razorpay.pay(order(user))
    razorpay.down = True
    assert verify(user, payment).json()["result"] == "pending"
    assert plan(user)[1] == "trial"
    path = f"/billing/invoices/{invoices(user)[0]['id']}/check"
    assert api("POST", path, user).json()["code"] == "RAZORPAY_UNAVAILABLE"
    # A second order now could make the customer pay twice.
    assert api("POST", "/billing/razorpay/order", user, json={"plan_slug": "growth"}).json()["code"] == "PAYMENT_PENDING"
    razorpay.down = False
    assert api("POST", path, user).json()["result"] == "active"
    assert plan(user) == ("growth", "paid", True)


def test_false_signature_changes_nothing(user, make_user, order, razorpay, verify, plan, invoices, sql):
    payment = razorpay.pay(order(user))
    response = verify(user, payment, "0" * 64)
    assert (response.status_code, response.json()["code"]) == (400, "PAYMENT_SIGNATURE_INVALID")
    assert invoices(user)[0]["state"] == "open" and plan(user)[1] == "trial"
    assert sql("SELECT razorpay_payment_id p FROM billing_invoices") == [{"p": None}]
    # Nor can somebody else use this payment.
    assert verify(make_user("other@example.com"), payment).status_code == 404


def test_signature_of_another_order_is_refused(user, order, razorpay, verify):
    first = razorpay.pay(order(user, "growth"))
    second = order(user, "scale")
    forged = {**first, "order_id": second}
    assert verify(user, forged, sign(KEY_SECRET, f"{first['order_id']}|{first['id']}")).status_code == 400


def test_client_cannot_choose_the_price(api, user, razorpay):
    api("POST", "/billing/razorpay/order", user, json={
        "plan_slug": "scale", "billing_cycle": "annual", "amount": 1, "amount_paise": 1, "discount_percent": 99})
    assert [o["amount"] for o in razorpay.orders.values()] == [9999 * 12 * 80]


def test_wrong_amount_or_currency_needs_a_person(api, admin, user, order, razorpay, webhook, plan, invoices, make_user):
    assert webhook("payment.captured", razorpay.pay(order(user), amount=100)).json() == {"status": "needs_review"}
    other = make_user("other@example.com")
    webhook("payment.captured", razorpay.pay(order(other), currency="USD"))
    assert plan(user)[1] == plan(other)[1] == "trial"
    [invoice] = invoices(user)
    assert invoice["state"] == "review" and "amount" in invoice["message"]
    assert api("GET", "/admin/overview", admin).json()["payments_to_review"] == 2
    path = f"/admin/payments/{invoice['id']}/activate"
    assert api("POST", path, user).status_code == 403
    assert api("POST", path, admin).status_code == 200
    assert plan(user) == ("growth", "paid", True)
    assert api("POST", path, admin).status_code == 409


def test_orders_need_a_plan_that_is_sold(api, user, order, sql, razorpay):
    assert order(user, "nothing", status=404)["code"] == "PLAN_NOT_FOUND"
    sql("UPDATE plans SET is_active = false WHERE slug = 'growth'")
    try:
        assert order(user, "growth", status=404)["code"] == "PLAN_NOT_FOUND"
    finally:
        sql("UPDATE plans SET is_active = true WHERE slug = 'growth'")
    razorpay.down = True
    assert order(user, status=502)["code"] == "RAZORPAY_UNAVAILABLE"


# --- The webhook ----------------------------------------------------------------------------------


def test_webhook_needs_a_valid_signature(user, order, razorpay, webhook, plan, monkeypatch, sql):
    payment = razorpay.pay(order(user))
    for refused in ({"signature": ""}, {"signature": b"\xe9"}, {"secret": KEY_SECRET}, {"signature": "0" * 64}):
        assert webhook("payment.captured", payment, **refused).status_code == 400
    monkeypatch.setattr("app.core.config.settings.RAZORPAY_WEBHOOK_SECRET", "")
    assert webhook("payment.captured", payment, secret="").status_code == 503
    assert plan(user)[1] == "trial" and sql("SELECT * FROM payment_events") == []


def test_webhook_survives_unexpected_bodies(webhook):
    for raw in (b"not json", b"[]", b"\xff\xfe", b"1"):
        assert webhook("", raw=raw).status_code == 400
    assert webhook("", raw=b" " * (256 * 1024 + 1)).status_code == 413
    for body in ({}, {"event": 5, "payload": []}, {"event": "payment.captured", "payload": {"payment": {"entity": None}}},
                 {"event": "payment.captured", "payload": {"payment": {"entity": {"id": ["x"], "order_id": {}}}}},
                 {"event": "invoice.paid"}, {"event": "payment.captured\x00"}):
        assert webhook("", raw=json.dumps(body).encode()).json()["status"] in ("ignored", "unknown_payment")


def test_unknown_payment_is_recorded_only(webhook, razorpay, sql):
    assert webhook("payment.captured", razorpay.pay("order_of_someone")).json() == {"status": "unknown_payment"}
    assert sql("SELECT outcome FROM payment_events") == [{"outcome": "unknown_payment"}]


def test_duplicate_events_count_once(api, user, order, razorpay, webhook, sql):
    payment = razorpay.pay(order(user))
    results = [webhook("payment.captured", payment, event_id="evt_same").json()["status"] for _ in range(3)]
    assert results == ["paid", "duplicate", "duplicate"]
    before = api("GET", "/billing/subscription", user).json()["ends_at"]
    # The same news under other ids and names.
    assert webhook("order.paid", payment).json()["status"] == "already_applied"
    assert webhook("payment.captured", payment).json()["status"] == "already_applied"
    assert api("GET", "/billing/subscription", user).json()["ends_at"] == before
    assert len(sql("SELECT * FROM payment_events")) == 3


@pytest.mark.parametrize("same_id", [True, False])
def test_events_at_the_same_moment(user, order, razorpay, webhook, verify, invoices, same_id):
    payment = razorpay.pay(order(user))
    events = [lambda i=i: webhook("payment.captured", payment, event_id="evt_1" if same_id else f"evt_{i}") for i in range(6)]
    answers = together(*events, lambda: verify(user, payment))
    assert {a.status_code for a in answers} == {200}
    assert [a.json().get("status") for a in answers].count("paid") <= 1
    [invoice] = invoices(user)
    start, end = (datetime.fromisoformat(invoice[k]) for k in ("period_start", "period_end"))
    assert invoice["state"] == "paid" and end - start == timedelta(days=30)


def test_two_payments_at_the_same_moment_add_up(api, user, order, razorpay, webhook):
    payments = [razorpay.pay(order(user)) for _ in range(3)]
    answers = together(*(lambda p=p: webhook("payment.captured", p) for p in payments))
    assert [a.json()["status"] for a in answers] == ["paid"] * 3
    ends = datetime.fromisoformat(api("GET", "/billing/subscription", user).json()["ends_at"])
    assert timedelta(days=89, hours=23) < ends - datetime.now(timezone.utc) <= timedelta(days=90)


def test_order_of_events_does_not_matter(user, order, razorpay, webhook, plan, invoices):
    payment = razorpay.pay(order(user))
    webhook("payment.captured", payment)
    for late in ("authorized", "failed"):
        webhook(f"payment.{late}", {**payment, "status": late})
    assert plan(user) == ("growth", "paid", True) and invoices(user)[0]["state"] == "paid"


def test_failed_attempt_can_be_followed_by_a_good_one(user, order, razorpay, webhook, plan, invoices):
    order_id = order(user)
    failed = razorpay.pay(order_id, "failed", error_code="BAD_REQUEST_ERROR", error_description="Declined by the bank")
    assert webhook("payment.failed", failed).json()["status"] == "failed"
    assert (invoices(user)[0]["state"], invoices(user)[0]["message"]) == ("failed", "Declined by the bank")
    assert plan(user)[1] == "trial"
    assert webhook("payment.captured", razorpay.pay(order_id)).json()["status"] == "paid"
    assert plan(user)[1] == "paid" and invoices(user)[0]["message"] is None


def test_failed_processing_is_delivered_again(user, order, razorpay, webhook, plan, monkeypatch, sql):
    """The event must not count as done if its effect was not stored."""
    from app.core import payments
    payment, real = razorpay.pay(order(user)), payments.update_periods

    async def broken(*_):
        raise RuntimeError("stop")
    monkeypatch.setattr(payments, "update_periods", broken)
    try:
        assert webhook("payment.captured", payment, event_id="evt_1").status_code == 500
    except RuntimeError:
        pass  # The test client passes the error on; a real client gets the 500.
    assert sql("SELECT * FROM payment_events") == [] and plan(user)[1] == "trial"
    monkeypatch.setattr(payments, "update_periods", real)
    assert webhook("payment.captured", payment, event_id="evt_1").json()["status"] == "paid"


def test_paid_twice_is_shown_to_administrators(api, admin, user, order, razorpay, webhook, plan):
    order_id = order(user)
    first, second = razorpay.pay(order_id), razorpay.pay(order_id)
    webhook("payment.captured", first)
    assert webhook("payment.captured", second).json()["status"] == "second_payment"
    assert api("GET", "/admin/payments", admin).json()[0]["status"] == "Paid twice"
    lost = {"id": "disp_1", "payment_id": second["id"], "status": "lost"}
    assert webhook("payment.dispute.lost", second, lost).json()["status"] == "second_payment_disputed"
    refund = {**second, "amount_refunded": second["amount"], "status": "refunded"}
    assert webhook("refund.processed", refund).json()["status"] == "second_payment_refunded"
    assert plan(user) == ("growth", "paid", True)
    assert api("GET", "/admin/payments", admin).json()[0]["status"] == "Test payment"


def test_production_does_not_take_payments_without_the_webhook():
    from tests.test_config_and_migration import run_python
    from tests.test_final_hardening import SERVER
    keys = {**SERVER, "RAZORPAY_KEY_ID": "rzp_live_leak-me", "RAZORPAY_KEY_SECRET": "x"}
    result = run_python("import app.core.config", **keys)
    assert result.returncode != 0 and "RAZORPAY_WEBHOOK_SECRET must be set" in result.stderr
    assert "leak-me" not in result.stderr
    assert run_python("import app.core.config", **keys, RAZORPAY_WEBHOOK_SECRET="x").returncode == 0


# --- Refunds and disputes ---------------------------------------------------------------------------


def test_refund_ends_the_plan_and_partial_refund_does_not(user, buy, webhook, plan, invoices, end_trial):
    end_trial()
    payment = buy(user)
    assert webhook("refund.processed", {**payment, "amount_refunded": 1000}).json()["status"] == "partly_refunded"
    assert plan(user) == ("growth", "paid", True) and invoices(user)[0]["amount_refunded"] == 10
    full = {**payment, "amount_refunded": payment["amount"], "status": "refunded"}
    assert webhook("refund.processed", full).json()["status"] == "refunded"
    # An older event arrives late.
    webhook("refund.processed", {**payment, "amount_refunded": 1000})
    webhook("payment.captured", payment)
    assert plan(user) == ("starter", "trial", False)
    assert (invoices(user)[0]["state"], invoices(user)[0]["amount_refunded"]) == ("refunded", 4999)


def test_refund_before_its_payment(user, order, razorpay, webhook, plan, invoices):
    payment = razorpay.pay(order(user))
    webhook("refund.processed", {**payment, "amount_refunded": payment["amount"], "status": "refunded"})
    assert webhook("payment.captured", payment).json()["status"] == "already_applied"
    assert plan(user)[1] == "trial" and invoices(user)[0]["state"] == "refunded"


def test_returned_authorisation_was_never_a_payment(user, order, razorpay, webhook, invoices, plan):
    payment = razorpay.pay(order(user), "authorized")
    webhook("payment.authorized", payment)
    assert invoices(user)[0]["state"] == "pending"
    webhook("refund.processed", {**payment, "amount_refunded": payment["amount"], "status": "refunded"})
    assert (invoices(user)[0]["state"], invoices(user)[0]["has_receipt"]) == ("failed", False)
    assert plan(user)[1] == "trial"


def test_refund_of_one_period_moves_the_next_forward(api, user, buy, webhook):
    first = buy(user)
    buy(user)
    webhook("refund.processed", {**first, "amount_refunded": first["amount"], "status": "refunded"})
    ends = datetime.fromisoformat(api("GET", "/billing/subscription", user).json()["ends_at"])
    assert timedelta(days=29) < ends - datetime.now(timezone.utc) <= timedelta(days=30)


@pytest.mark.parametrize("final,kept", [("won", True), ("lost", False)])
def test_disputes(user, buy, webhook, plan, invoices, end_trial, final, kept):
    end_trial()
    payment = buy(user)
    dispute = {"id": "disp_1", "payment_id": payment["id"], "status": "open"}
    webhook("payment.dispute.created", payment, dispute)
    assert plan(user)[2] is False and invoices(user)[0]["state"] == "disputed"
    webhook(f"payment.dispute.{final}", payment, {**dispute, "status": final})
    assert plan(user)[2] is kept
    # Late and repeated news does not reopen it.
    webhook("payment.dispute.under_review", payment, {**dispute, "status": "under_review"})
    webhook("payment.captured", payment)
    assert plan(user)[2] is kept
    assert invoices(user)[0]["state"] == ("paid" if kept else "dispute_lost")


def test_revenue_leaves_out_what_was_returned(api, admin, make_user, buy, webhook, monkeypatch):
    a, b, c = (make_user(f"{x}@example.com") for x in "abc")
    buy(a)
    refunded, lost = buy(b), buy(c)
    webhook("refund.processed", {**refunded, "amount_refunded": 99900})
    webhook("payment.dispute.lost", lost, {"id": "disp_1", "payment_id": lost["id"], "status": "lost"})
    monkeypatch.setattr("app.core.config.settings.RAZORPAY_KEY_ID", "rzp_live_x")
    data = api("GET", "/admin/overview", admin).json()
    assert (data["revenue_total_inr"], data["paid_users"]) == (4999 + 4000, 2)


# --- Trials and expiry --------------------------------------------------------------------------------


def test_trial_length_and_plan(api, user):
    trial = api("GET", "/billing/subscription", user).json()
    left = datetime.fromisoformat(trial["ends_at"]) - datetime.now(timezone.utc)
    assert (trial["kind"], trial["plan_slug"], trial["locations_limit"]) == ("trial", "starter", 1)
    assert timedelta(days=13, hours=23) < left <= timedelta(days=14)


CLOSED = [
    ("POST", "/reviews", {"location_id": 1, "reviewer_name": "A", "source": "in_person", "not_from_google": True, "rating": 5, "text": "x"}),
    ("PUT", "/reviews/1/action", {"action": "YES"}), ("POST", "/reviews/bulk-action", {"review_ids": [1], "action": "YES"}),
    ("POST", "/reviews/1/regenerate-ai", {}), ("POST", "/locations", {"name": "Shop", "address": "Road 1", "city": "Pune"}),
    ("POST", "/offers", {"title": "x", "description": "x"}), ("POST", "/settings/ai/preview", {}),
    ("POST", "/settings/whatsapp/test", {"phone_number": "+919876543100"}), ("POST", "/google/oauth/start", None),
    ("POST", "/google/oauth/complete", {"code": "x", "state": "x"}), ("GET", "/google/accounts", None),
    ("GET", "/google/locations?account=accounts/1", None),
    ("POST", "/google/links", {"account": "accounts/1", "google_location": "locations/1"}),
    ("POST", "/google/links/1/sync-reviews", None),
]
OPEN = ["/reviews", "/locations", "/settings/ai", "/billing/subscription", "/billing/invoices", "/plans", "/offers",
        "/google/status", "/support/tickets", "/auth/me"]


def test_nothing_new_after_the_trial_but_everything_stays(api, user, add_review, end_trial, sql, twilio):
    review_id = add_review(user).json()["id"]
    before = sql("SELECT * FROM reviews"), sql("SELECT * FROM locations")
    end_trial()
    sent = len(twilio.messages)
    for method, path, body in CLOSED:
        response = api(method, path, user, json=body)
        assert (response.status_code, response.json()["code"]) == (402, "TRIAL_ENDED"), (path, response.text)
    for path in OPEN:
        assert api("GET", path, user).status_code == 200, path
    assert (sql("SELECT * FROM reviews"), sql("SELECT * FROM locations")) == before
    assert len(twilio.messages) == sent
    assert api("GET", f"/reviews?location_id={before[1][0]['id']}", user).json()["items"][0]["id"] == review_id


def test_paying_opens_it_again_and_expiry_closes_it(user, buy, end_trial, add_review, pass_days, plan):
    end_trial()
    assert add_review(user).status_code == 402
    buy(user)
    assert add_review(user).status_code in (200, 201)
    pass_days(29)
    assert plan(user)[2] is True
    pass_days(1.01)
    assert plan(user) == ("growth", "paid", False)
    assert add_review(user).json()["code"] == "PLAN_ENDED"


def test_whatsapp_answers_change_nothing_after_expiry(client, user, api, sql, end_trial):
    from app.core.database import AsyncSessionLocal
    from app.core import subscription

    location = api("GET", "/locations", user).json()[0]["id"]
    business = sql("SELECT id FROM businesses")[0]["id"]

    async def problem():
        async with AsyncSessionLocal() as db:
            return await subscription.access_problem(db, business, location)
    assert client.portal.call(problem) is None
    end_trial()
    assert client.portal.call(problem).status_code == 402


@pytest.mark.parametrize("email,same_phone", [
    ("asha+2@example.com", False), ("ASHA@example.com", False), ("new@example.com", True)])
def test_a_new_account_is_no_new_trial(api, verify_phone, sql, email, same_phone):
    phone = "+919811111111"
    assert api("POST", "/auth/signup", json=signup_body("asha@example.com", phone, verify_phone(phone))).status_code == 201
    ended = datetime.now(timezone.utc) - timedelta(days=3)
    sql("UPDATE trial_claims SET trial_ends_at = :t", t=ended)
    # Even after the account is gone.
    sql("DELETE FROM users")
    phone = phone if same_phone else "+919822222222"
    response = api("POST", "/auth/signup", json=signup_body(email, phone, verify_phone(phone)))
    assert response.status_code == 201, response.text
    token = session_of(response)
    assert api("GET", "/billing/subscription", token).json()["has_access"] is False
    assert api("POST", "/settings/ai/preview", token, json={}).json()["code"] == "TRIAL_ENDED"


def test_gmail_dots_are_the_same_mailbox_and_others_are_not():
    from app.core.trials import _identifiers
    same = {tuple(_identifiers(e, "+91")) for e in ("a.sha@gmail.com", "asha+x@googlemail.com", "ASHA@gmail.com")}
    assert len(same) == 1
    assert _identifiers("a.sha@example.com", "+91") != _identifiers("asha@example.com", "+91")


def test_trial_claims_hold_no_contact_data(user, sql):
    claims = sql("SELECT identifier FROM trial_claims")
    assert len(claims) == 2 and all(re.fullmatch("[0-9a-f]{64}", c["identifier"]) for c in claims)


# --- Limits ---------------------------------------------------------------------------------------------


def test_location_limit(user, add_location, buy, api):
    assert add_location(user).json()["code"] == "LOCATION_LIMIT_REACHED"
    buy(user)
    assert [add_location(user, f"L{i}").status_code < 300 for i in range(5)] == [True] * 4 + [False]
    assert len(api("GET", "/locations", user).json()) == 5


def test_location_limit_holds_for_requests_at_the_same_moment(user, add_location, buy, api):
    buy(user)
    answers = together(*(lambda i=i: add_location(user, f"L{i}") for i in range(10)))
    assert sum(a.status_code < 300 for a in answers) == 4
    assert len(api("GET", "/locations", user).json()) == 5


def test_google_link_cannot_pass_the_location_limit(api, connect, google, user, sql):  # noqa: F811
    connect(user)
    existing = api("GET", "/locations", user).json()[0]["id"]
    assert link(api, user, G1).json()["code"] == "LOCATION_LIMIT_REACHED"
    assert link(api, user, G1, location_id=existing).status_code == 201
    assert link(api, user, G2).json()["code"] == "LOCATION_LIMIT_REACHED"
    assert len(sql("SELECT * FROM locations")) == 1


def test_review_limit(api, user, add_review, sql):
    sql("UPDATE plans SET reviews_limit = 3 WHERE slug = 'starter'")
    location = api("GET", "/locations", user).json()[0]["id"]
    answers = together(*(lambda: add_review(user, location) for _ in range(8)))
    assert sum(a.status_code < 300 for a in answers) == 3
    assert {a.json()["code"] for a in answers if a.status_code >= 300} == {"REVIEW_LIMIT_REACHED"}
    subscription = api("GET", "/billing/subscription", user).json()
    assert (subscription["reviews_used"], subscription["reviews_limit"]) == (3, 3)
    # Deleting does not give the allowance back.
    sql("DELETE FROM reviews")
    assert add_review(user, location).json()["code"] == "REVIEW_LIMIT_REACHED"
    # A new month does.
    sql("UPDATE monthly_usage SET month = month - interval '1 month'")
    assert add_review(user, location).status_code < 300


# --- Coupons ----------------------------------------------------------------------------------------------


def test_checkout_charges_what_the_quote_says(user, coupon, quote, order, razorpay):
    coupon("SAVE10")
    coupon("FLAT", discount_type="fixed", discount_amount_inr=1000)
    for code, total in ((None, 499900), ("save10 ", 449910), ("FLAT", 399900)):
        shown = quote(user, code).json()
        assert (shown["base_paise"], shown["total_paise"]) == (499900, total)
        assert shown["base_paise"] - shown["discount_paise"] == total
        assert razorpay.orders[order(user, coupon=code)]["amount"] == total


@pytest.mark.parametrize("rules,plan_slug,cycle,message", [
    ({"valid_until": "2020-01-01"}, "growth", "monthly", "expired"),
    ({"plan_slugs": ["scale"]}, "growth", "monthly", "not for this plan"),
    ({"discount_type": "fixed", "discount_amount_inr": 5000}, "growth", "monthly", "cannot be used for this plan"),
])
def test_rules_hold_at_the_checkout(user, coupon, quote, order, razorpay, rules, plan_slug, cycle, message):
    coupon("RULE", **rules)
    assert message in quote(user, "RULE", plan_slug, cycle).json()["detail"]
    assert order(user, plan_slug, cycle, "RULE", status=400)["code"] == "COUPON_INVALID"
    assert razorpay.orders == {}


def test_last_day_is_the_whole_day_in_india(user, coupon, quote):
    india = timezone(timedelta(hours=5, minutes=30))
    today = datetime.now(india).date()
    coupon("TODAY", valid_until=today.isoformat())
    coupon("YESTERDAY", valid_until=(today - timedelta(days=1)).isoformat())
    assert quote(user, "TODAY").status_code == 200 and quote(user, "YESTERDAY").status_code == 400


def test_coupon_once_per_customer(user, coupon, quote, buy, make_user, sql):
    coupon("ONCE", max_uses_per_user=1)
    buy(user, coupon="ONCE")
    assert "already used" in quote(user, "ONCE").json()["detail"]
    # A second account with the same phone number is the same customer.
    other = make_user("other@example.com")
    assert quote(other, "ONCE").status_code == 200
    sql("UPDATE users SET phone = '+919800000000'")
    assert "already used" in quote(other, "ONCE").json()["detail"]


def test_first_purchase_only(user, coupon, quote, buy, webhook):
    coupon("FIRST", first_purchase_only=True)
    assert quote(user, "FIRST").status_code == 200
    payment = buy(user)
    assert "first purchase" in quote(user, "FIRST").json()["detail"]
    webhook("refund.processed", {**payment, "amount_refunded": payment["amount"], "status": "refunded"})
    assert quote(user, "FIRST").status_code == 400


def test_last_use_goes_to_one_customer(api, coupon, make_user, monkeypatch):
    from app.core import coupons
    real = coupons.require_usable

    async def slow(*args, **kwargs):
        """The others arrive between the check and the order."""
        found = await real(*args, **kwargs)
        await asyncio.sleep(0.3)
        return found
    monkeypatch.setattr(coupons, "require_usable", slow)
    coupon("LAST", max_uses=1)
    tokens = [make_user(f"c{i}@example.com") for i in range(4)]
    answers = together(*(lambda t=t: api("POST", "/billing/razorpay/order", t, json={
        "plan_slug": "growth", "coupon_code": "LAST"}) for t in tokens))
    assert sorted(a.status_code for a in answers) == [200, 400, 400, 400]


def test_an_old_checkout_does_not_keep_the_coupon(sql, user, coupon, order, razorpay, webhook, make_user, plan, buy, invoices):
    coupon("LAST", max_uses=1)
    old = order(user, coupon="LAST")
    sql("UPDATE billing_invoices SET created_at = created_at - interval '31 minutes'")
    other = make_user("other@example.com")
    buy(other, coupon="LAST")
    # The money for the old checkout arrives: nobody gets the plan for less without a decision.
    assert webhook("payment.captured", razorpay.pay(old)).json()["status"] == "needs_review"
    assert plan(user)[1] == "trial" and invoices(user)[0]["state"] == "review"


def test_several_open_checkouts_use_a_coupon_once(user, coupon, order, razorpay, webhook):
    coupon("ONCE", max_uses_per_user=1)
    payments = [razorpay.pay(order(user, coupon="ONCE")) for _ in range(3)]
    answers = together(*(lambda p=p: webhook("payment.captured", p) for p in payments))
    assert sorted(a.json()["status"] for a in answers) == ["needs_review", "needs_review", "paid"]


def test_coupons_are_described_by_their_rules(coupon, api, admin):
    made = coupon("ALL", valid_until="2099-12-31", plan_slugs=["scale"], first_purchase_only=True, max_uses=5, note="internal")
    assert made["description"] == "10% off, Pro plan, monthly billing, first purchase only, until 31 Dec 2099"
    assert "internal" not in made["description"]


@pytest.mark.parametrize("body", [
    {"discount_percent": 100}, {"discount_percent": 0}, {"discount_percent": -5}, {},
    {"discount_type": "fixed"}, {"discount_type": "fixed", "discount_amount_inr": 0},
    {"discount_type": "fixed", "discount_amount_inr": 10, "discount_percent": 5},
    {"discount_percent": 5, "discount_amount_inr": 10}, {"discount_percent": 5, "max_uses": 0},
    {"discount_percent": 5, "code": "a b"},
])
def test_impossible_coupons_are_refused(api, admin, body):
    assert api("POST", "/admin/coupons", admin, json={"code": "CODE", **body}).status_code == 422


def test_used_coupon_is_switched_off_not_deleted(api, admin, user, coupon, buy, quote):
    made = coupon("KEEP")
    buy(user, coupon="KEEP")
    assert api("DELETE", f"/admin/coupons/{made['id']}", admin).json()["status"] == "off"
    [row] = api("GET", "/admin/coupons", admin).json()
    assert (row["status"], row["uses_count"]) == ("off", 1)
    assert quote(user, "KEEP").status_code == 400
    assert api("POST", "/admin/coupons", admin, json={"code": "keep", "discount_percent": 5}).status_code == 409


def test_no_coupons_are_invented_or_listed(api, admin, user):
    assert api("GET", "/admin/coupons", admin).json() == []
    assert api("GET", "/coupons", user).status_code == 404
    assert api("GET", "/admin/coupons", user).status_code == 403


# --- Plans, receipts, private data ---------------------------------------------------------------------------


def test_plans_show_the_price_that_is_charged(api, quote, user, sql):
    sql("DELETE FROM plans")
    plans = api("GET", "/plans", user).json()  # An empty catalogue is filled
    assert [p["slug"] for p in plans] == ["growth", "scale"]
    for p in plans:
        assert quote(user, plan=p["slug"]).json()["total_paise"] == p["price_inr"] * 100
        assert quote(user, plan=p["slug"], cycle="annual").json()["total_paise"] == round(p["price_inr_annual"] * 100)


def test_receipt_adds_up(api, user, coupon, buy, order, invoices):
    coupon("SAVE10")
    buy(user, coupon="SAVE10")
    page = api("GET", f"/billing/invoices/{invoices(user)[0]['id']}/pdf", user).text
    assert all(text in page for text in ("₹4,999<", "-₹499.90<", "₹4,499.10<", "Receipt REV-", "Coupon SAVE10"))
    order(user)
    unpaid = api("GET", f"/billing/invoices/{invoices(user)[0]['id']}/pdf", user).text
    assert "This is not a receipt" in unpaid and "Total paid" not in unpaid


def test_other_customers_payments_are_invisible(api, user, buy, make_user, invoices):
    buy(user)
    other = make_user("other@example.com")
    assert invoices(other) == []
    for method, path in (("GET", "pdf"), ("POST", "check")):
        assert api(method, f"/billing/invoices/{invoices(user)[0]['id']}/{path}", other).status_code == 404


def test_old_way_to_choose_a_plan_is_gone(api, user, plan):
    assert api("POST", "/billing/subscribe", user, json={"plan_slug": "scale"}).status_code in (404, 405, 410)
    assert plan(user)[0] == "starter"


def test_login_answer_has_no_plan_of_its_own(api, user):
    assert "subscription_status" not in api("GET", "/auth/me", user).json()
    assert api("POST", "/auth/login", json={"email": "owner@example.com", "password": PASSWORD}).status_code == 200


# --- The migration ----------------------------------------------------------------------------------------------


def test_migration_keeps_access_and_switches_off_unclear_coupons(api, make_user, sql):
    paid, never, old = (make_user(f"{x}@example.com") for x in ("paid", "never", "old"))
    alembic("downgrade", "f4a8c1d7e9b2")
    try:
        sql("DELETE FROM coupons")
        sql("UPDATE users SET subscription_status = 'active', current_plan_slug = 'growth', subscription_renews_at = now() + interval '20 days' "
            "WHERE email <> 'old@example.com'")
        sql("UPDATE users SET subscription_status = 'trial', subscription_renews_at = now() - interval '5 days' WHERE email = 'old@example.com'")
        for number, email, payment in ((1, "paid@example.com", "pay_a"), (2, "never@example.com", None)):
            sql("INSERT INTO billing_invoices (created_at, updated_at, invoice_number, user_id, plan_name, plan_slug, billing_cycle, "
                "currency, amount, amount_paise, discount_amount, payment_method, status, razorpay_payment_id, razorpay_signature, paid_at) "
                "SELECT now(), now(), :n, id, 'Growth', 'growth', 'monthly', 'INR', 4999, 499900, 0, 'Razorpay', 'Paid', :p, :p2, "
                "now() - interval '10 days' FROM users WHERE email = :e", n=f"I-{number}", p=payment, p2=payment, e=email)
        for code, percent, until in (("WELCOME50", 50, "31 Dec 2099"), ("ANNUAL20", 20, "31 Dec 2099"), ("FOUNDER100", 100, "31 Dec 2099"),
                                     ("SCALEFAST", 15, "31 Dec 2099"), ("ODD", 10, "soon"), ("OPEN", 10, "")):
            sql("INSERT INTO coupons (id, code, discount_text, discount_percent, valid_till, uses_count, is_active) "
                "VALUES (:c, :c2, 'x', :p, :u, 0, true)", c=code, c2=code, p=percent, u=until)
    finally:
        alembic("upgrade", "head")

    def state(token):
        s = api("GET", "/billing/subscription", token).json()
        return s["plan_slug"], s["kind"], s["has_access"]
    assert state(paid) == ("growth", "paid", True)
    assert state(never) == ("growth", "unverified", True)
    assert state(old) == ("starter", "trial", False)
    coupons = {c["code"]: c for c in sql("SELECT * FROM coupons")}
    assert {c for c, row in coupons.items() if row["is_active"]} == {"WELCOME50", "OPEN"}
    assert coupons["WELCOME50"]["first_purchase_only"] and coupons["WELCOME50"]["billing_cycles"] == ["monthly"]
    assert str(coupons["ANNUAL20"]["valid_until"]) == "2099-12-31" and coupons["ANNUAL20"]["billing_cycles"] == ["annual"]
    # The same hashes as at signup, so the new trial is refused.
    from app.core.trials import _identifiers
    phone = sql("SELECT phone FROM users WHERE email = 'old@example.com'")[0]["phone"]
    assert len(sql("SELECT * FROM trial_claims WHERE identifier = ANY(:i)", i=_identifiers("old@example.com", phone))) == 2

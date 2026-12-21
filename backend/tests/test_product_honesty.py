"""The API claims no reply, sentiment, payment or customer that cannot be verified. Google is simulated."""
from datetime import datetime, timedelta, timezone

import pytest

from tests.test_google import connect, google, start, user  # noqa: F401
from tests.test_google_review_sync import at_google, stored, sync  # noqa: F401
from tests.test_google_reviews import linked, review  # noqa: F401
from tests.test_review_analytics import act, add_manual, ago, at, imported, replied  # noqa: F401


@pytest.fixture
def admin(api, make_user, sql):
    token = make_user("admin@example.com")
    sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")

    def run(path):
        response = api("GET", f"/admin{path}", token)
        assert response.status_code == 200, response.text
        return response.json()
    return run


# --- Where a reply is ---------------------------------------------------------------------


@pytest.mark.parametrize("action,posting,google_state,has_reply,stage", [
    ("WAITING", "NOT_CONNECTED", None, False, "WAITING"),
    ("APPROVED", "NOT_CONNECTED", None, False, "APPROVED"),
    ("EDITED", "NOT_CONNECTED", None, False, "EDITED"),
    ("SKIPPED", "NOT_CONNECTED", None, False, "SKIPPED"),
    ("APPROVED", "PENDING", None, False, "UNCONFIRMED"),
    ("APPROVED", "POSTED", "PENDING", True, "UNCONFIRMED"),
    ("APPROVED", "POSTED", "REJECTED", True, "REJECTED"),
    ("APPROVED", "FAILED", None, False, "FAILED"),
    ("APPROVED", "POSTED", "APPROVED", True, "PUBLISHED"),
    # Somebody else's reply is public, but not published by us.
    ("WAITING", "NOT_CONNECTED", "APPROVED", True, "REPLIED_ON_GOOGLE"),
    ("APPROVED", "NOT_CONNECTED", None, True, "REPLIED_ON_GOOGLE"),
    ("WAITING", "NOT_CONNECTED", "PENDING", True, "UNCONFIRMED"),
    ("WAITING", "NOT_CONNECTED", "REJECTED", True, "REJECTED"),
    # A decision after the rejection counts.
    ("APPROVED", "NOT_CONNECTED", "REJECTED", True, "APPROVED"),
])
def test_reply_stage(api, linked, imported, sql, action, posting, google_state, has_reply, stage):  # noqa: F811
    imported(at(ago(days=1), **({"reviewReply": replied(ago(hours=1), google_state)} if has_reply else {})))
    sql("UPDATE reviews SET action_status = :a, google_posting_status = :p, "
        "google_posting_attempted_at = CASE WHEN CAST(:t AS boolean) THEN now() END",
        a=action, p=posting, t=posting != "NOT_CONNECTED")
    [row] = api("GET", "/reviews", linked).json()["items"]
    assert row["reply_stage"] == stage
    for other in ("WAITING", "APPROVED", "PUBLISHED", stage):
        found = api("GET", "/reviews", linked, params={"stage": other}).json()["items"]
        assert len(found) == (other == stage)


def test_stages_can_be_combined_and_unknown_ones_are_refused(api, linked, add_manual):  # noqa: F811
    add_manual()
    assert len(api("GET", "/reviews", linked, params={"stage": "SKIPPED,WAITING"}).json()["items"]) == 1
    assert api("GET", "/reviews", linked, params={"stage": "Posted"}).status_code == 422


def test_an_empty_reply_cannot_be_approved(api, linked, imported, add_manual, stored):  # noqa: F811
    imported(at(ago(days=1)))
    google_id, manual_id = stored()["r1"]["id"], add_manual()
    for action in ("YES", "EDIT"):
        response = api("PUT", f"/reviews/{google_id}/action", linked, json={"action": action, "reply_text": "  "})
        assert response.status_code == 400
    result = api("POST", "/reviews/bulk-action", linked, json={"review_ids": [google_id, manual_id], "action": "YES"}).json()
    assert (result["updated"], result["without_draft"]) == (1, 1)
    assert "Nothing was posted" in result["message"] and "1 not approved" in result["message"]
    assert stored()["r1"]["action_status"] == "WAITING"


# --- No sentiment for Google reviews ----------------------------------------------------------


def test_google_reviews_have_no_sentiment(api, linked, imported, add_manual, sql):  # noqa: F811
    imported(at(ago(days=1), starRating="ONE"), at(ago(days=1), "r2"))
    add_manual("Manual", rating=1)
    # As stored by an earlier version.
    sql("UPDATE reviews SET sentiment = 'Negative', sentiment_source = 'rating' WHERE google_review_id IS NOT NULL")
    rows = api("GET", "/reviews", linked).json()["items"]
    assert {(r["from_google"], r["sentiment"]) for r in rows} == {(True, None), (False, "Negative")}
    assert all(r["sentiment_source"] is None for r in rows if r["from_google"])
    filtered = api("GET", "/reviews", linked, params={"sentiment": "Negative"}).json()["items"]
    assert [r["reviewer_name"] for r in filtered] == ["Manual"]
    # Its stars bring a Google review into the alerts, never a label.
    alerts = api("GET", "/reviews/alerts/negative", linked).json()["items"]
    assert sorted((r["from_google"], r["rating"]) for r in alerts) == [(False, 1), (True, 1)]


# --- Admin: only verified payments ---------------------------------------------------------------

INVOICE = """INSERT INTO billing_invoices (created_at, updated_at, invoice_number, user_id, plan_name, plan_slug,
    billing_cycle, currency, amount, amount_paise, discount_amount, payment_method, status, coupon_applied,
    razorpay_payment_id, razorpay_signature, paid_at, verified_at, amount_paid_paise, period_start, period_end)
    SELECT now(), now(), :n, id, 'Growth', 'growth', 'monthly', 'INR', :a, :a2, 0, 'Razorpay', :s, :c, :p, :p2, :t,
        :v, :a2, CAST(:v AS timestamptz), CAST(:v AS timestamptz) + interval '30 days'
    FROM users WHERE email = :e"""


@pytest.fixture
def pay(sql):
    count = iter(range(1, 99))

    def run(email, amount=100, status="Paid", verified=True, days=0, coupon=None):
        number = next(count)
        payment = f"pay_{number}" if verified else None
        paid_at = datetime.now(timezone.utc) - timedelta(days=days) if status == "Paid" else None
        sql(INVOICE, n=f"INV-{number}", a=amount, a2=amount * 100, s=status, c=coupon, e=email,
            p=payment, p2=payment, t=paid_at, v=paid_at if verified else None)
        if status == "Paid":
            sql("UPDATE users SET subscription_status = 'active', subscription_renews_at = :r, trial_ends_at = now() WHERE email = :e",
                r=datetime.now(timezone.utc) + timedelta(days=30 - days), e=email)
    return run


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.RAZORPAY_KEY_ID", "rzp_live_x")


@pytest.fixture
def customers(make_user, pay):
    for name in ("paid", "expired", "unverified", "trial", "failed"):
        make_user(f"{name}@example.com")
    pay("paid@example.com", 100, coupon="WELCOME50")
    pay("expired@example.com", 40, days=45)
    pay("unverified@example.com", 7000, verified=False, coupon="WELCOME50")
    pay("failed@example.com", 500, status="failed")


@pytest.mark.usefixtures("live", "customers")
def test_revenue_and_paid_users_come_from_verified_payments(admin):
    data = admin("/overview")
    assert (data["revenue_total_inr"], data["revenue_30_days_inr"]) == (140, 100)
    assert (data["total_users"], data["paid_users"], data["trial_users"], data["ended_users"]) == (6, 1, 2, 1)
    assert not {"net_profit_inr", "monthly_revenue_inr", "razorpay_revenue_inr", "active_paid", "cancelled_users"} & set(data)


@pytest.mark.usefixtures("live", "customers")
def test_users_and_payments_show_their_real_state(admin):
    states = {u["email"].split("@")[0]: u["payment_status"] for u in admin("/users")}
    assert states == {"paid": "Paid", "expired": "Plan ended", "unverified": "Unverified", "trial": "Trial",
                      "failed": "Trial", "admin": None}


@pytest.mark.usefixtures("live", "customers")
def test_payment_list(admin):
    assert {(p["amount"], p["status"]) for p in admin("/payments")} == {
        (100, "Paid"), (40, "Paid"), (7000, "Unverified"), (500, "Failed")}


@pytest.mark.usefixtures("live", "customers")
def test_coupon_uses_are_counted(admin, sql):
    # 142 invented uses, as earlier versions stored them
    sql("INSERT INTO coupons (id, code, discount_text, discount_percent, valid_till, uses_count, is_active) VALUES "
        "('1', 'WELCOME50', '', 50, '', 142, true), ('2', 'OTHER', '', 5, '', 142, true)")
    admin_coupons = admin("/coupons")
    assert {c["code"]: c["uses_count"] for c in admin_coupons}["WELCOME50"] == 1
    assert sum(c["uses_count"] for c in admin_coupons) == 1


@pytest.mark.usefixtures("customers")
def test_test_payments_are_no_revenue(admin):
    data = admin("/overview")
    assert (data["payments_live"], data["paid_users"]) == (False, None)
    assert (data["revenue_total_inr"], data["revenue_30_days_inr"]) == (None, None)
    assert "Test payment" in {p["status"] for p in admin("/payments")}


def test_users_have_no_invented_plan_or_connection(admin, linked, make_user):  # noqa: F811
    make_user("second@example.com")
    rows = {u["email"]: u for u in admin("/users")}
    assert rows["admin@example.com"]["plan"] is None
    assert rows["second@example.com"]["connected"] is False
    assert [u["connected"] for e, u in rows.items() if e not in ("admin@example.com", "second@example.com")] == [True]


def test_support_tickets_are_listed(admin, api, make_user):
    token = make_user()
    response = api("POST", "/support/tickets", token, json={
        "subject": "Help", "category": "Billing", "description": "Something is wrong", "priority": "Normal"})
    assert response.status_code in (200, 201), response.text
    assert [(t["subject"], t["status"]) for t in admin("/support-tickets")] == [("Help", "Open")]


@pytest.mark.parametrize("path", ["/payments", "/support-tickets", "/overview", "/users"])
def test_admin_figures_need_an_administrator(api, make_user, path):
    assert api("GET", f"/admin{path}", make_user()).status_code == 403


def test_ai_preview_says_when_it_is_a_template(api, make_user, gemini):
    gemini.fail = True
    result = api("POST", "/settings/ai/preview", make_user(), json={"sample_review_text": "Good", "rating": 5})
    assert result.status_code == 200, result.text
    assert result.json()["ai_status"] == "fallback"

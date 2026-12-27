"""The approved business rules: upgrade credits, disputes, chosen locations, provisional prices,
retired coupons, and no counting of Google reviews. Razorpay is simulated; the database is temporary."""
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import alembic
from tests.test_billing import (  # noqa: F401
    add_location, add_review, admin, buy, coupon, end_trial, invoices, order, pass_days, plan, quote, razorpay, real_limits,
    together, user, verify, webhook,
)
from tests.test_google import G1, connect, google, link, start  # noqa: F401
from tests.test_google_review_sync import at_google  # noqa: F401
from tests.test_google_reviews import review

DAY = timedelta(days=1)
GROWTH, PRO = 499900, 999900


@pytest.fixture
def subscription(api):
    return lambda token: api("GET", "/billing/subscription", token).json()


@pytest.fixture
def ends_in(subscription):
    return lambda token: datetime.fromisoformat(subscription(token)["ends_at"]) - datetime.now(timezone.utc)


def about(actual, expected, tolerance=timedelta(hours=2)):
    assert abs(actual - expected) < tolerance, (actual, expected)


@pytest.fixture
def history(sql):
    return lambda: [(r["event"], r["details"]) for r in sql("SELECT event, details FROM billing_history ORDER BY id")]


@pytest.fixture
def dispute(razorpay, webhook):  # noqa: F811
    """Razorpay reports a dispute of this payment."""
    def run(payment, status, dispute_id="disp_1", event=None):
        entity = {"id": dispute_id, "payment_id": payment["id"], "status": status, "amount_deducted": 0}
        razorpay.disputes[dispute_id] = {**razorpay.disputes.get(dispute_id, {}), **entity}
        name = event or {"open": "created"}.get(status, status)
        return webhook(f"payment.dispute.{name}", payment, entity).json()["status"]
    return run


@pytest.fixture
def pause_days(sql, pass_days):  # noqa: F811
    """Time passes while the dispute is open."""
    def run(days):
        pass_days(days)
        sql("UPDATE users SET billing_held_since = billing_held_since - :d * interval '1 day'", d=days)
    return run


def refunded(payment, amount=None):
    amount = payment["amount"] if amount is None else amount
    return {**payment, "amount_refunded": amount, "status": "refunded" if amount == payment["amount"] else "captured"}


# --- Provisional prices and Starter ------------------------------------------------------------------


def test_prices_need_a_session(api, user):  # noqa: F811
    assert api("GET", "/plans").status_code == 401
    assert [p["slug"] for p in api("GET", "/plans", user).json()] == ["growth", "scale"]


@pytest.mark.parametrize("key,confirmed,allowed", [
    ("rzp_test_key", False, True), ("rzp_live_key", False, False), ("rzp_live_key", True, True)])
def test_live_checkout_waits_for_confirmed_prices(api, user, quote, razorpay, monkeypatch, key, confirmed, allowed):  # noqa: F811
    monkeypatch.setattr("app.core.config.settings.RAZORPAY_KEY_ID", key)
    monkeypatch.setattr("app.core.config.settings.PRICES_CONFIRMED", confirmed)
    shown = quote(user).json()
    assert (shown["can_pay"], shown["prices_confirmed"]) == (allowed, confirmed)
    answer = api("POST", "/billing/razorpay/order", user, json={"plan_slug": "growth"})
    assert answer.status_code == (200 if allowed else 503)
    if not allowed:
        assert answer.json()["code"] == "PRICES_NOT_CONFIRMED" and razorpay.requests == []


@pytest.fixture
def starter(buy, sql):  # noqa: F811
    """Buys Starter as an earlier customer did, when it was still sold."""
    def run(token, **kwargs):
        sql("UPDATE plans SET is_active = true WHERE slug = 'starter'")
        payment = buy(token, "starter", **kwargs)
        sql("UPDATE plans SET is_active = false WHERE slug = 'starter'")
        return payment
    return run


@pytest.fixture
def listed(api):
    return lambda token: [p["slug"] for p in api("GET", "/plans", token).json()]


def test_new_customers_cannot_buy_starter(user, make_user, starter, buy, order, quote, listed, end_trial, sql):  # noqa: F811
    starter(make_user("other@example.com"))  # Somebody else has it: that helps nobody
    def refused():
        assert listed(user) == ["growth", "scale"]
        assert order(user, "starter", status=404)["code"] == "PLAN_NOT_FOUND" and quote(user, plan="starter").status_code == 404
    refused()  # in the trial, which has the limits of Starter
    end_trial()
    refused()
    sql("UPDATE users SET subscription_status = 'active', current_plan_slug = 'starter' WHERE email = 'owner@example.com'")
    refused()  # A plan that was never paid is no paid plan
    buy(user)
    refused()  # A customer of another plan


@pytest.mark.parametrize("cycle,price,days", [("monthly", 199900, 30), ("annual", 1999 * 12 * 80, 365)])
def test_starter_customers_renew_on_their_terms(
    user, starter, buy, quote, listed, end_trial, plan, subscription, ends_in, pass_days, cycle, price, days,  # noqa: F811
):
    starter(user)
    end_trial()
    pass_days(10)
    assert listed(user) == ["starter", "growth", "scale"]
    shown = quote(user, plan="starter", cycle=cycle).json()
    assert (shown["total_paise"], shown["credit_paise"], shown["starts_now"]) == (price, 0, False)
    assert buy(user, "starter", cycle=cycle)["amount"] == price
    assert plan(user) == ("starter", "paid", True)
    state = subscription(user)
    assert (state["locations_limit"], state["reviews_limit"]) == (1, 500)
    about(ends_in(user), (20 + days) * DAY)


def test_expired_starter_customers_can_come_back(user, starter, buy, quote, listed, end_trial, plan, ends_in, pass_days):  # noqa: F811
    starter(user)
    end_trial()
    pass_days(200)
    assert plan(user) == ("starter", "paid", False)
    assert "starter" in listed(user) and quote(user, plan="starter").json()["starts_now"] is True
    assert buy(user, "starter")["amount"] == 199900
    assert plan(user) == ("starter", "paid", True)
    about(ends_in(user), 30 * DAY)


def test_who_still_counts_as_a_starter_customer(user, starter, buy, webhook, dispute, listed, end_trial):  # noqa: F811
    end_trial()
    first = starter(user)
    upgrade = buy(user)
    assert "starter" not in listed(user)  # They chose a larger plan
    webhook("refund.processed", refunded(upgrade))
    assert "starter" in listed(user)  # That was undone
    dispute(first, "lost")
    assert "starter" not in listed(user)  # Now nothing was paid for Starter


def test_refunded_starter_is_no_paid_plan(user, starter, webhook, order):  # noqa: F811
    webhook("refund.processed", refunded(starter(user)))
    order(user, "starter", status=404)


# --- Coupons -------------------------------------------------------------------------------------------


def test_no_coupon_on_top_of_the_annual_discount(user, coupon, quote, order, razorpay):  # noqa: F811
    coupon("SAVE10")
    refused = quote(user, "SAVE10", cycle="annual")
    assert refused.status_code == 400 and "already includes a discount" in refused.json()["detail"]
    assert order(user, cycle="annual", coupon="SAVE10", status=400)["code"] == "COUPON_INVALID"
    assert quote(user, cycle="annual").json()["total_paise"] == 4999 * 12 * 80


@pytest.mark.parametrize("code", ["FOUNDER100", "SCALEFAST", "ANNUAL20"])
def test_retired_coupons_are_kept_and_useless(api, admin, user, quote, sql, code):  # noqa: F811
    # Even if somebody switches it on in the database.
    sql("INSERT INTO coupons (id, code, discount_text, discount_percent, valid_till, uses_count, is_active) VALUES ('1', :c, '', 20, '', 0, true)", c=code)
    for cycle in ("monthly", "annual"):
        assert quote(user, code, cycle=cycle).status_code == 400
    assert api("DELETE", "/admin/coupons/1", admin).status_code == 409
    assert api("GET", "/admin/coupons", admin).json()[0]["status"] == "off"
    sql("DELETE FROM coupons")
    assert api("POST", "/admin/coupons", admin, json={"code": code, "discount_percent": 5}).status_code == 409


# --- Upgrade credits --------------------------------------------------------------------------------------


def test_upgrade_takes_off_the_unused_part(user, buy, quote, pass_days, ends_in, subscription, sql, history):  # noqa: F811
    buy(user)
    pass_days(10)
    shown = quote(user, plan="scale").json()
    assert abs(shown["credit_paise"] - GROWTH * 20 // 30) < GROWTH / 30 / 12  # to within two hours
    assert (shown["total_paise"], shown["extra_seconds"], shown["starts_now"]) == (PRO - shown["credit_paise"], 0, True)
    paid = buy(user, "scale")
    assert paid["amount"] == shown["total_paise"]
    assert subscription(user)["plan_slug"] == "scale" and subscription(user)["upcoming"] == []
    about(ends_in(user), 30 * DAY)
    # The calculation can be checked afterwards.
    [row] = sql("SELECT * FROM upgrade_credits")
    assert row["amount_paise"] == row["value_paise"] * row["remaining_seconds"] // row["total_seconds"] == shown["credit_paise"]
    assert (row["value_paise"], row["total_seconds"]) == (GROWTH, 30 * 86400) and row["applied_at"]
    assert history()[-1] == ("upgraded", {
        "paid_paise": paid["amount"], "credit_paise": shown["credit_paise"], "extra_seconds": 0, "sources": [1]})


def test_credit_counts_what_was_paid_after_discount_and_refund(user, coupon, buy, quote, webhook):  # noqa: F811
    coupon("HALF", discount_percent=50)
    payment = buy(user, coupon="HALF")
    assert quote(user, plan="scale").json()["credit_paise"] == payment["amount"] == GROWTH // 2
    webhook("refund.processed", refunded(payment, 100000))
    assert quote(user, plan="scale").json()["credit_paise"] == GROWTH // 2 - 100000


def test_waiting_periods_are_credited_too(user, buy, quote):  # noqa: F811
    buy(user)
    buy(user)
    assert abs(quote(user, plan="scale").json()["credit_paise"] - 2 * GROWTH) < GROWTH / 30 / 12


def test_larger_credit_becomes_time_and_costs_nothing(api, user, buy, quote, razorpay, ends_in, plan, invoices, history):  # noqa: F811
    paid = buy(user, cycle="annual")["amount"]
    shown = quote(user, plan="scale").json()
    assert shown["total_paise"] == 0
    surplus = shown["credit_paise"] - PRO
    assert shown["extra_seconds"] == surplus * 30 * 86400 // PRO
    orders = len(razorpay.orders)
    body = {"plan_slug": "scale", "expected_total_paise": 0}
    done = api("POST", "/billing/razorpay/order", user, json=body).json()
    assert (done["order_id"], done["amount"], len(razorpay.orders)) == (None, 0, orders)
    assert plan(user) == ("scale", "paid", True)
    about(ends_in(user), timedelta(days=30, seconds=shown["extra_seconds"]))
    assert abs(shown["credit_paise"] - paid) < paid / 365 / 12
    new, old = invoices(user)
    assert (new["amount"], new["credit"], new["state"], old["state"]) == (0, shown["credit_paise"] / 100, "paid", "upgraded")
    page = api("GET", f"/billing/invoices/{new['id']}/pdf", user).text
    assert "Credit for unused time" in page and "became extra time" in page and "₹9,999<" in page
    # The same request again must not spend anything twice.
    assert api("POST", "/billing/razorpay/order", user, json=body).json()["code"] == "PRICE_CHANGED"
    assert [e for e, _ in history()].count("upgraded") == 1


def test_free_upgrades_at_the_same_moment(api, user, buy, sql, ends_in):  # noqa: F811
    buy(user, cycle="annual")
    body = {"plan_slug": "scale", "expected_total_paise": 0}
    answers = together(*(lambda: api("POST", "/billing/razorpay/order", user, json=body) for _ in range(5)))
    assert sorted(a.status_code for a in answers) == [200, 409, 409, 409, 409]
    assert sql("SELECT count(*) n FROM upgrade_credits WHERE applied_at IS NOT NULL") == [{"n": 1}]


def test_paid_upgrades_at_the_same_moment_use_a_credit_once(user, buy, order, razorpay, webhook, sql, invoices):  # noqa: F811
    buy(user)
    payments = [razorpay.pay(order(user, "scale")) for _ in range(3)]
    answers = together(*(lambda p=p: webhook("payment.captured", p) for p in payments))
    assert sorted(a.json()["status"] for a in answers) == ["needs_review", "needs_review", "paid"]
    assert sql("SELECT count(*) n FROM upgrade_credits WHERE applied_at IS NOT NULL") == [{"n": 1}]
    assert sorted(i["state"] for i in invoices(user)) == ["paid", "review", "review", "upgraded"]


def test_the_database_refuses_a_second_use(user, buy, sql):  # noqa: F811
    from sqlalchemy.exc import IntegrityError
    buy(user)
    buy(user, "scale")
    with pytest.raises(IntegrityError):
        sql("INSERT INTO upgrade_credits (invoice_id, source_invoice_id, amount_paise, value_paise, remaining_seconds, total_seconds, "
            "calculated_at, applied_at) SELECT invoice_id, source_invoice_id, 1, 1, 1, 1, now(), now() FROM upgrade_credits")


def test_duplicate_and_late_events_do_not_upgrade_twice(user, buy, order, razorpay, webhook, ends_in, history, sql):  # noqa: F811
    first = buy(user)
    payment = razorpay.pay(order(user, "scale"))
    for event_id in ("evt_a", "evt_a", "evt_b"):
        webhook("payment.captured", payment, event_id=event_id)
    before = sql("SELECT period_start, period_end, credit_paise, extra_seconds, ended_at FROM billing_invoices ORDER BY id")
    webhook("order.paid", payment)
    webhook("payment.captured", first)
    webhook("payment.failed", {**payment, "status": "failed"})
    assert sql("SELECT period_start, period_end, credit_paise, extra_seconds, ended_at FROM billing_invoices ORDER BY id") == before
    assert [e for e, _ in history()] == ["started", "upgraded"]


def test_upgrade_paid_too_late_or_after_a_refund_needs_a_person(api, admin, user, buy, order, razorpay, webhook, sql, plan):  # noqa: F811
    source = buy(user)
    late, changed = order(user, "scale"), order(user, "scale")
    sql("UPDATE billing_invoices SET created_at = created_at - interval '31 minutes' WHERE razorpay_order_id = :o", o=late)
    assert webhook("payment.captured", razorpay.pay(late)).json()["status"] == "needs_review"
    webhook("refund.processed", refunded(source, 100000))
    assert webhook("payment.captured", razorpay.pay(changed)).json()["status"] == "needs_review"
    assert plan(user) == ("growth", "paid", True)
    # Accepting it uses the credit that exists now.
    [invoice] = sql("SELECT id FROM billing_invoices WHERE razorpay_order_id = :o", o=changed)
    assert api("POST", f"/admin/payments/{invoice['id']}/activate", admin).status_code == 200
    assert plan(user) == ("scale", "paid", True)
    [used] = sql("SELECT value_paise FROM upgrade_credits WHERE applied_at IS NOT NULL")
    assert used["value_paise"] == GROWTH - 100000


def test_smaller_plan_bought_while_the_upgrade_was_open_becomes_time(user, buy, order, razorpay, webhook, ends_in, plan):  # noqa: F811
    upgrade = order(user, "scale")  # full price, there was nothing to credit
    buy(user)
    webhook("payment.captured", razorpay.pay(upgrade))
    assert plan(user) == ("scale", "paid", True)
    about(ends_in(user), timedelta(days=30, seconds=GROWTH * 30 * 86400 // PRO))


def test_price_that_changed_is_not_charged(api, user, razorpay):  # noqa: F811
    answer = api("POST", "/billing/razorpay/order", user, json={"plan_slug": "growth", "expected_total_paise": 1})
    assert (answer.status_code, answer.json()["code"], razorpay.orders) == (409, "PRICE_CHANGED", {})


def test_no_smaller_payment_than_razorpay_takes():
    from app.core.credits import charge
    result = charge(PRO, 0, "monthly", PRO - 40)
    assert (result.amount_paise, result.extra_seconds) == (100, 60 * 30 * 86400 // PRO)
    assert charge(PRO, 0, "monthly", PRO).amount_paise == 0


@pytest.mark.parametrize("how", ["refund", "dispute"])
def test_upgrade_ends_when_the_payment_behind_its_credit_goes_back(user, buy, webhook, dispute, plan, end_trial, sql, how):  # noqa: F811
    end_trial()
    source = buy(user)
    buy(user, "scale")
    webhook("refund.processed", refunded(source)) if how == "refund" else dispute(source, "lost")
    assert plan(user)[2] is False
    assert [r["end_reason"] for r in sql("SELECT end_reason FROM billing_invoices ORDER BY id")] == ["upgraded", "credit_returned"]


# --- Disputes ----------------------------------------------------------------------------------------------


def test_open_dispute_pauses_and_won_gives_back_the_exact_time(
    api, user, buy, dispute, add_review, subscription, pass_days, pause_days, sql, history,  # noqa: F811
):
    payment = buy(user)
    buy(user)  # waits behind it
    pass_days(10)
    assert dispute(payment, "open") == "dispute_open"
    assert add_review(user).json()["code"] == "PAYMENT_DISPUTED"
    assert api("GET", "/reviews", user).status_code == 200
    state = subscription(user)
    assert (state["plan_slug"], state["has_access"], state["on_hold"]) == ("growth", False, True)
    assert api("POST", "/billing/quote", user, json={"plan_slug": "scale"}).json()["code"] == "PAYMENT_DISPUTED"
    assert api("POST", "/billing/razorpay/order", user, json={"plan_slug": "scale"}).json()["code"] == "PAYMENT_DISPUTED"
    dispute(payment, "under_review")
    pause_days(45)  # longer than the plan had left
    assert subscription(user)["plan_slug"] == "growth"
    before = sql("SELECT period_start, period_end FROM billing_invoices ORDER BY id")
    for _ in range(3):  # Told several times
        dispute(payment, "won")
    paused = timedelta(microseconds=dict(history())["resumed"]["microseconds"])
    about(paused, 45 * DAY)
    after = sql("SELECT period_start, period_end FROM billing_invoices ORDER BY id")
    assert (after[0]["period_start"], after[0]["period_end"]) == (before[0]["period_start"], before[0]["period_end"] + paused)
    assert (after[1]["period_start"], after[1]["period_end"]) == (before[1]["period_start"] + paused, before[1]["period_end"] + paused)
    assert [e for e, _ in history()].count("resumed") == 1
    assert add_review(user).status_code < 300 and subscription(user)["on_hold"] is False


def test_final_outcomes_at_the_same_moment_count_once(user, buy, webhook, dispute, pause_days, history, sql):  # noqa: F811
    payment = buy(user)
    dispute(payment, "open")
    pause_days(5)
    end = sql("SELECT period_end e FROM billing_invoices")[0]["e"]
    won = {"id": "disp_1", "payment_id": payment["id"], "status": "won"}
    together(*(lambda: webhook("payment.dispute.won", payment, won) for _ in range(6)))
    assert [e for e, _ in history()].count("resumed") == 1
    about(sql("SELECT period_end e FROM billing_invoices")[0]["e"] - end, 5 * DAY)


def test_lost_dispute_ends_only_that_payment(user, buy, dispute, plan, pause_days, ends_in, end_trial, subscription):  # noqa: F811
    end_trial()
    first = buy(user)
    buy(user)
    dispute(first, "open")
    pause_days(3)
    dispute(first, "lost")
    assert plan(user) == ("growth", "paid", True)
    about(ends_in(user), 30 * DAY)  # The second period starts now
    # Late news changes nothing.
    for status in ("open", "won", "closed", "under_review"):
        assert dispute(first, status) == "already_applied"
    assert plan(user) == ("growth", "paid", True)


def test_dispute_about_a_later_period_pauses_when_that_begins(
    api, user, buy, dispute, plan, end_trial, pass_days, pause_days, subscription, ends_in, sql, history, add_review,  # noqa: F811
):
    end_trial()
    buy(user)
    second = buy(user)
    dispute(second, "open")
    assert plan(user) == ("growth", "paid", True) and history()[-1][0] == "dispute_open"
    pass_days(29)
    assert plan(user) == ("growth", "paid", True) and add_review(user).status_code < 300
    pass_days(3)  # The disputed period began two days ago, without any event
    assert plan(user) == ("growth", "paid", False) and subscription(user)["on_hold"]
    assert add_review(user).json()["code"] == "PAYMENT_DISPUTED"
    assert api("POST", "/billing/razorpay/order", user, json={"plan_slug": "scale"}).json()["code"] == "PAYMENT_DISPUTED"
    pause_days(40)
    for _ in range(2):
        dispute(second, "won")
    assert plan(user) == ("growth", "paid", True)
    about(ends_in(user), 30 * DAY)  # All of it: it was paused from its first moment
    about(timedelta(microseconds=dict(history())["resumed"]["microseconds"]), 42 * DAY)
    assert [e for e, _ in history()].count("resumed") == 1


def test_two_disputes_about_the_running_plan_both_have_to_end(user, buy, dispute, plan):  # noqa: F811
    first = buy(user)
    dispute(first, "open", "disp_a")
    dispute(first, "open", "disp_b")
    dispute(first, "won", "disp_a")
    assert plan(user)[2] is False
    dispute(first, "under_review", "disp_a")  # late
    dispute(first, "won", "disp_b")
    assert plan(user)[2] is True


def test_next_disputed_period_does_not_run_after_the_first_is_lost(user, buy, dispute, plan, end_trial, pause_days, ends_in):  # noqa: F811
    end_trial()
    first, second = buy(user), buy(user)
    dispute(second, "open", "disp_b")
    dispute(first, "open", "disp_a")
    pause_days(6)
    dispute(first, "lost", "disp_a")
    assert plan(user) == ("growth", "paid", False)
    pause_days(6)
    dispute(second, "won", "disp_b")
    assert plan(user) == ("growth", "paid", True)
    about(ends_in(user), 30 * DAY)


# --- Disputes that have nothing to do with the running plan


@pytest.mark.parametrize("status", ["open", "under_review", "action_required", "closed"])
def test_dispute_about_a_period_that_is_over_pauses_nothing(
    api, user, buy, dispute, plan, end_trial, pass_days, ends_in, history, add_review, quote, status,  # noqa: F811
):
    end_trial()
    old = buy(user)
    pass_days(45)
    buy(user)
    before = ends_in(user)
    dispute(old, status)
    assert plan(user) == ("growth", "paid", True)
    about(ends_in(user), before, timedelta(minutes=1))
    assert add_review(user).status_code < 300
    # Also buying goes on.
    assert quote(user, plan="scale").json()["credit_paise"] > 0
    buy(user, "scale")
    assert plan(user) == ("scale", "paid", True)
    dispute(old, "lost")
    assert plan(user) == ("scale", "paid", True)
    assert not {"paused", "resumed"} & {e for e, _ in history()}


def test_old_dispute_does_not_pause_a_trial_or_an_ended_plan(user, buy, dispute, plan, end_trial, pass_days):  # noqa: F811
    old = buy(user)
    pass_days(45)
    dispute(old, "open")
    assert plan(user) == ("starter", "trial", True)
    end_trial()
    assert plan(user) == ("growth", "paid", False)
    buy(user)
    assert plan(user) == ("growth", "paid", True)


def test_ambiguous_old_dispute_still_goes_to_an_administrator(
    api, admin, user, buy, dispute, plan, end_trial, pass_days, sql, ends_in,  # noqa: F811
):
    end_trial()
    old = buy(user)
    pass_days(45)
    buy(user)
    before = ends_in(user)
    dispute(old, "closed")
    assert plan(user)[2] is True
    assert api("GET", "/admin/overview", admin).json()["payments_to_review"] == 1
    invoice = sql("SELECT id FROM billing_invoices ORDER BY id LIMIT 1")[0]["id"]
    decision = {"dispute_id": "disp_1", "outcome": "end"}
    assert api("POST", f"/admin/payments/{invoice}/resolve-dispute", admin, json=decision).status_code == 200
    assert plan(user)[2] is True and api("GET", "/admin/overview", admin).json()["payments_to_review"] == 0
    about(ends_in(user), before, timedelta(minutes=1))


# --- Disputes about the credit behind an upgrade


@pytest.mark.parametrize("outcome,access", [("won", True), ("lost", False)])
def test_dispute_follows_the_credit_through_every_upgrade(
    user, starter, buy, dispute, plan, end_trial, pause_days, ends_in, sql, outcome, access,  # noqa: F811
):
    end_trial()
    first = starter(user)
    buy(user)
    buy(user, "scale")  # Pro runs on the credit of Growth, and that on the credit of Starter
    before = ends_in(user)
    dispute(first, "open")
    assert plan(user) == ("scale", "paid", False)
    assert [r["d"] for r in sql("SELECT disputed_since IS NOT NULL d FROM billing_invoices ORDER BY id")] == [True] * 3
    pause_days(8)
    dispute(first, outcome)
    assert plan(user)[2] is access
    if access:
        about(ends_in(user), before, timedelta(minutes=1))
        assert sql("SELECT count(*) n FROM billing_invoices WHERE disputed_since IS NOT NULL") == [{"n": 0}]


def test_dispute_about_the_credit_of_an_upgrade_that_is_over_pauses_nothing(
    user, buy, dispute, plan, end_trial, pass_days,  # noqa: F811
):
    end_trial()
    source = buy(user)
    buy(user, "scale")
    pass_days(45)
    buy(user, "scale")
    dispute(source, "open")
    assert plan(user) == ("scale", "paid", True)
    dispute(source, "lost")
    assert plan(user) == ("scale", "paid", True)


def test_disputed_payment_gives_no_credit(user, buy, order, razorpay, webhook, dispute, quote, plan, sql, pass_days):  # noqa: F811
    buy(user)
    waiting, planned = buy(user), None
    planned = razorpay.pay(order(user, "scale"))  # counts on both
    full = quote(user, plan="scale").json()["credit_paise"]
    dispute(waiting, "open")
    assert abs(quote(user, plan="scale").json()["credit_paise"] - full // 2) < GROWTH / 30 / 6
    assert webhook("payment.captured", planned).json()["status"] == "needs_review"
    buy(user, "scale")
    assert plan(user) == ("scale", "paid", True)  # It does not run on disputed money
    [row] = sql("SELECT ended_at, period_start FROM billing_invoices WHERE razorpay_payment_id = :p", p=waiting["id"])
    assert row["ended_at"] is None and row["period_start"] > datetime.now(timezone.utc) + 29 * DAY
    dispute(waiting, "won")
    pass_days(31)
    assert plan(user) == ("growth", "paid", True)


# --- News that arrives late


def test_news_of_a_dispute_after_the_period_is_over(user, buy, dispute, plan, end_trial, pass_days, history):  # noqa: F811
    end_trial()
    old = buy(user)
    pass_days(29)
    buy(user)
    pass_days(2)  # The first period ended yesterday; only now Razorpay's message arrives
    dispute(old, "open")
    assert plan(user) == ("growth", "paid", True)
    dispute(old, "won")
    assert plan(user) == ("growth", "paid", True) and "resumed" not in dict(history())


def test_outcome_before_the_beginning(user, buy, dispute, plan, history):  # noqa: F811
    payment = buy(user)
    dispute(payment, "won")
    for late in ("open", "under_review", "closed"):
        assert dispute(payment, late) == "already_applied"
    assert plan(user)[2] is True and "paused" not in dict(history())


def test_late_events_about_an_old_dispute_do_not_touch_a_paused_plan(
    user, buy, dispute, plan, end_trial, pass_days, pause_days, history, ends_in,  # noqa: F811
):
    end_trial()
    old = buy(user)
    pass_days(45)
    new = buy(user)
    dispute(old, "open", "disp_old")
    dispute(new, "open", "disp_new")
    pause_days(10)
    dispute(old, "won", "disp_old")
    assert plan(user) == ("growth", "paid", False) and "resumed" not in dict(history())
    pause_days(5)
    dispute(new, "won", "disp_new")
    dispute(old, "closed", "disp_old")
    assert plan(user) == ("growth", "paid", True)
    about(ends_in(user), 30 * DAY)  # The 15 days came back once


def test_dispute_before_its_payment(user, order, razorpay, webhook, dispute, plan):  # noqa: F811
    payment = razorpay.pay(order(user))
    dispute(payment, "open")
    assert webhook("payment.captured", payment).json()["status"] == "paid"
    assert plan(user) == ("growth", "paid", False)
    dispute(payment, "won")
    assert plan(user) == ("growth", "paid", True)


def test_payment_during_a_dispute_waits_for_a_person(api, admin, user, buy, order, razorpay, webhook, dispute, sql, plan):  # noqa: F811
    first, open_order = buy(user), order(user, "scale")
    dispute(first, "open")
    assert webhook("payment.captured", razorpay.pay(open_order)).json()["status"] == "needs_review"
    invoice = sql("SELECT id FROM billing_invoices WHERE razorpay_order_id = :o", o=open_order)[0]["id"]
    assert api("POST", f"/admin/payments/{invoice}/activate", admin).status_code == 409
    dispute(first, "won")
    assert api("POST", f"/admin/payments/{invoice}/activate", admin).status_code == 200
    assert plan(user) == ("scale", "paid", True)


def test_upgrade_and_dispute_at_the_same_moment(user, buy, order, razorpay, webhook, sql, plan):  # noqa: F811
    first = buy(user)
    payment = razorpay.pay(order(user, "scale"))
    opened = {"id": "disp_1", "payment_id": first["id"], "status": "open"}
    answers = together(lambda: webhook("payment.captured", payment), lambda: webhook("payment.dispute.created", first, opened))
    assert {a.status_code for a in answers} == {200}
    # Whoever came first: access is paused, and the credit was used at most once.
    assert plan(user)[2] is False
    assert sql("SELECT count(*) n FROM upgrade_credits WHERE applied_at IS NOT NULL")[0]["n"] in (0, 1)
    webhook("payment.dispute.won", first, {**opened, "status": "won"})
    assert plan(user)[2] is True


@pytest.mark.parametrize("razorpay_says,refund,access,waits", [
    ("closed", 0, False, True), ("won", 0, True, False), ("lost", 0, False, False), ("won", 1000, False, True),
    ("closed", 1000, False, True)])
def test_closed_asks_razorpay_and_restores_only_a_clear_win(
    api, admin, user, buy, razorpay, webhook, plan, end_trial, razorpay_says, refund, access, waits,  # noqa: F811
):
    end_trial()
    payment = buy(user)
    entity = {"id": "disp_1", "payment_id": payment["id"], "status": "open"}
    webhook("payment.dispute.created", payment, entity)
    razorpay.disputes["disp_1"] = {**entity, "status": razorpay_says, "amount_deducted": 0}
    razorpay.payments[payment["id"]]["amount_refunded"] = refund
    assert webhook("payment.dispute.closed", payment, {**entity, "status": "closed"}).json()["status"] == "dispute_closed"
    assert ("GET", "/v1/disputes/disp_1") in razorpay.requests and ("GET", f"/v1/payments/{payment['id']}") in razorpay.requests
    assert plan(user)[2] is access
    assert api("GET", "/admin/overview", admin).json()["payments_to_review"] == int(waits)


@pytest.mark.parametrize("outcome,access", [("restore", True), ("end", False)])
def test_administrator_decides_about_a_closed_dispute(
    api, admin, user, buy, razorpay, dispute, plan, end_trial, pause_days, ends_in, outcome, access, sql, invoices,  # noqa: F811
):
    end_trial()
    payment = buy(user)
    path = f"/admin/payments/{invoices(user)[0]['id']}"
    body = {"dispute_id": "disp_1", "outcome": outcome}
    dispute(payment, "open")
    assert api("POST", f"{path}/resolve-dispute", admin, json=body).status_code == 409  # still open
    razorpay.down = True
    dispute(payment, "closed")
    assert plan(user)[2] is False and invoices(user)[0]["state"] == "dispute_closed"
    assert api("POST", f"{path}/check-dispute", admin).status_code == 502
    razorpay.down = False
    checked = api("POST", f"{path}/check-dispute", admin).json()
    assert (checked["dispute_status"], checked["needs_decision"]) == ("closed", True)
    pause_days(4)
    assert api("POST", f"{path}/resolve-dispute", user, json=body).status_code == 403
    assert api("POST", f"{path}/resolve-dispute", admin, json=body).status_code == 200
    assert api("POST", f"{path}/resolve-dispute", admin, json=body).status_code == 409
    for late in ("open", "closed", "won", "lost"):
        assert dispute(payment, late) == "already_applied"
    assert plan(user)[2] is access
    if access:
        about(ends_in(user), 30 * DAY)
    assert sql("SELECT outcome FROM admin_audit_events WHERE action = :a ORDER BY id DESC LIMIT 1",
               a=f"payment.dispute_{outcome}") == [{"outcome": "refused"}]


def test_upgrade_whose_own_dispute_came_first(user, buy, order, razorpay, webhook, dispute, pass_days, plan, sql):  # noqa: F811
    """Until the upgrade is confirmed, the smaller plan runs on, so its credit is what is left then."""
    buy(user)
    payment = razorpay.pay(order(user, "scale", cycle="annual"))
    sql("DELETE FROM upgrade_credits")  # Nothing planned: everything is calculated when it is paid
    dispute(payment, "open")
    assert plan(user) == ("growth", "paid", True)
    pass_days(9)
    sql("UPDATE billing_invoices SET created_at = now() WHERE verified_at IS NULL")
    webhook("payment.captured", payment)
    [credit] = sql("SELECT amount_paise a FROM upgrade_credits")
    assert abs(credit["a"] - GROWTH * 21 // 30) < GROWTH / 30 / 12
    assert plan(user) == ("scale", "paid", False)
    dispute(payment, "won")
    assert plan(user) == ("scale", "paid", True)


def test_upgrade_that_is_already_lost_leaves_the_smaller_plan(api, admin, user, buy, order, razorpay, webhook, dispute, plan, sql):  # noqa: F811
    buy(user)
    planned, late = razorpay.pay(order(user, "scale")), razorpay.pay(order(user, "scale"))
    dispute(planned, "lost", "disp_a")
    webhook("payment.captured", planned)
    assert plan(user) == ("growth", "paid", True)
    assert sql("SELECT * FROM upgrade_credits WHERE applied_at IS NOT NULL") == []
    # Nor can it be accepted by hand.
    sql("UPDATE billing_invoices SET created_at = created_at - interval '31 minutes' WHERE razorpay_order_id = :o", o=late["order_id"])
    dispute(late, "lost", "disp_b")
    assert webhook("payment.captured", late).json()["status"] == "needs_review"
    invoice = sql("SELECT id FROM billing_invoices WHERE razorpay_order_id = :o", o=late["order_id"])[0]["id"]
    assert api("POST", f"/admin/payments/{invoice}/activate", admin).status_code == 409
    assert api("GET", "/admin/overview", admin).json()["payments_to_review"] == 0


# --- Refunds and cancellation ----------------------------------------------------------------------------------


def test_partial_refund_keeps_access_until_cancelled(api, admin, user, buy, webhook, plan, end_trial, invoices, history):  # noqa: F811
    end_trial()
    payment = buy(user)
    for _ in range(2):
        webhook("refund.processed", refunded(payment, 100000))
    assert plan(user)[2] is True
    path = f"/admin/payments/{invoices(user)[0]['id']}/end-plan"
    assert api("POST", path, user).status_code == 403
    assert api("POST", path, admin).status_code == 200
    assert plan(user)[2] is False and invoices(user)[0]["state"] == "ended"
    assert api("POST", path, admin).status_code == 409
    assert history() == [
        ("started", {"paid_paise": GROWTH, "credit_paise": 0, "extra_seconds": 0, "sources": []}),
        ("partly_refunded", {"refunded_paise": 100000}), ("ended", {"reason": "cancelled"})]


def test_repeated_full_refund_ends_once(user, buy, webhook, plan, end_trial, history):  # noqa: F811
    end_trial()
    payment = buy(user)
    together(*(lambda: webhook("refund.processed", refunded(payment)) for _ in range(5)))
    assert plan(user)[2] is False
    assert [e for e, _ in history()] == ["started", "ended"]


# --- Which locations stay after a downgrade -----------------------------------------------------------------------


@pytest.fixture
def small(sql):
    """A Growth plan with room for two locations, and three locations on Pro."""
    sql("UPDATE plans SET locations_limit = 2 WHERE slug = 'growth'")


@pytest.fixture
def shops(api, user, buy, add_location, small):  # noqa: F811
    buy(user, "scale")
    ids = [api("GET", "/locations", user).json()[0]["id"]]
    return ids + [add_location(user, name).json()["id"] for name in ("B", "C")]


@pytest.fixture
def working(api, user):  # noqa: F811
    return lambda: sorted(l["id"] for l in api("GET", "/locations", user).json() if l["in_plan"])


def test_customer_chooses_before_the_renewal_and_not_after(
    api, user, buy, shops, working, subscription, pass_days, add_review, sql,  # noqa: F811
):
    buy(user)
    [choice] = subscription(user)["choices"]
    assert (choice["limit"], choice["location_ids"]) == (2, shops[:2])
    path = f"/billing/invoices/{choice['invoice_id']}/locations"
    for wrong in ([shops[0]], shops, [shops[0], 9999], [shops[0], shops[0]]):
        assert api("PUT", path, user, json={"location_ids": wrong}).status_code == 400
    assert api("PUT", path, user, json={"location_ids": [shops[2], shops[0]]}).status_code == 204
    assert api("PUT", path, user, json={"location_ids": shops[1:]}).status_code == 204
    assert working() == shops  # Pro still runs
    pass_days(30.01)
    assert working() == shops[1:]
    assert api("PUT", path, user, json={"location_ids": shops[:2]}).json()["code"] == "LOCATION_CHOICE_FIXED"
    assert add_review(user, shops[0]).json()["code"] == "LOCATION_NOT_IN_PLAN" and add_review(user, shops[2]).status_code < 300
    assert sql("SELECT count(*) n FROM locations") == [{"n": 3}]


def test_without_a_choice_the_oldest_stay(user, buy, shops, working, pass_days, sql):  # noqa: F811
    sql("UPDATE locations SET created_at = now()")  # The same moment: then the id decides
    buy(user)
    pass_days(30.01)
    assert [working() for _ in range(3)] == [shops[:2]] * 3


def test_choice_in_the_checkout_and_a_deleted_location(api, user, shops, working, razorpay, webhook, pass_days):  # noqa: F811
    body = {"plan_slug": "growth", "location_ids": [shops[0], shops[2]]}
    assert api("POST", "/billing/razorpay/order", user, json={**body, "location_ids": [1]}).json()["code"] == "LOCATION_CHOICE_INVALID"
    order_id = api("POST", "/billing/razorpay/order", user, json=body).json()["order_id"]
    webhook("payment.captured", razorpay.pay(order_id))
    pass_days(30.01)
    assert working() == [shops[0], shops[2]]
    assert api("DELETE", f"/locations/{shops[0]}", user).status_code == 204
    assert working() == shops[1:]


def test_locations_of_others_cannot_be_chosen(api, user, buy, shops, make_user, subscription):  # noqa: F811
    buy(user)
    invoice = subscription(user)["choices"][0]["invoice_id"]
    other = make_user("other@example.com")
    assert api("PUT", f"/billing/invoices/{invoice}/locations", other, json={"location_ids": shops[:2]}).status_code == 404


# --- Reviews from Google ---------------------------------------------------------------------------------------------


def test_google_reviews_are_not_copied_by_default(api, user, connect, at_google, sql, monkeypatch):  # noqa: F811
    connect(user)
    location = api("GET", "/locations", user).json()[0]["id"]
    assert link(api, user, G1, location_id=location).status_code == 201
    asked = len(at_google.calls)
    monkeypatch.setattr("app.core.config.settings.GOOGLE_REVIEW_SYNC_ENABLED", False)
    answer = api("POST", f"/google/links/{location}/sync-reviews", user)
    assert (answer.status_code, answer.json()["code"]) == (503, "GOOGLE_SYNC_DISABLED")
    assert len(at_google.calls) == asked and sql("SELECT * FROM reviews") == []


def test_reviews_before_link_are_imported_and_counted(api, user, connect, at_google, sql, subscription):  # noqa: F811
    connect(user)
    location = api("GET", "/locations", user).json()[0]["id"]
    link(api, user, G1, location_id=location)
    later = (datetime.now(timezone.utc) + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    at_google.only(review("new", createTime=later, updateTime=later), *(review(f"secret-old-{i}", comment="old text") for i in range(3)))
    result = api("POST", f"/google/links/{location}/sync-reviews", user).json()
    assert (result["total"], result["created"], result["not_imported"]) == (4, 4, 0)
    assert {r["google_review_id"] for r in sql("SELECT google_review_id FROM reviews")} == {
        "new", "secret-old-0", "secret-old-1", "secret-old-2",
    }
    assert sql("SELECT reviews FROM monthly_usage")[0]["reviews"] == 4
    assert subscription(user)["reviews_used"] == 4


def test_production_refuses_to_copy_google_reviews():
    from tests.test_config_and_migration import run_python
    from tests.test_final_hardening import SERVER
    result = run_python("import app.core.config", **{**SERVER, "GOOGLE_REVIEW_SYNC_ENABLED": "true"})
    assert result.returncode != 0 and "GOOGLE_REVIEW_SYNC_ENABLED must stay false" in result.stderr
    assert run_python("import app.core.config", **{**SERVER, "GOOGLE_REVIEW_SYNC_ENABLED": "false"}).returncode == 0


def test_production_refuses_the_development_only_pilot():
    from tests.test_config_and_migration import run_python
    from tests.test_final_hardening import SERVER
    result = run_python(
        "import app.core.config",
        **{
            **SERVER,
            "GOOGLE_REVIEW_SYNC_PILOT_ENABLED": "true",
            "GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID": "1",
            "GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID": "1",
        },
    )
    assert result.returncode != 0 and "explicitly set to development or test" in result.stderr


# --- The migration -----------------------------------------------------------------------------------------------------


def test_migration_from_the_previous_version(api, user, buy, plan, sql):  # noqa: F811
    buy(user)
    end = sql("SELECT period_end e FROM billing_invoices")[0]["e"]
    alembic("downgrade", "a1c7e3f9b2d4")
    try:
        sql("UPDATE plans SET is_active = true WHERE slug = 'starter'")
        sql("INSERT INTO coupons (id, code, discount_text, discount_percent, valid_till, uses_count, is_active) VALUES "
            "('1', 'ANNUAL20', '', 20, '', 0, true), ('2', 'WELCOME50', '', 50, '', 0, true)")
        sql("UPDATE billing_invoices SET dispute_id = 'disp_9', dispute_status = 'open'")
    finally:
        alembic("upgrade", "head")
    assert sql("SELECT slug FROM plans WHERE NOT is_active") == [{"slug": "starter"}]
    assert sql("SELECT code FROM coupons WHERE is_active") == [{"code": "WELCOME50"}]
    assert sql("SELECT base_paise b, period_end e FROM billing_invoices") == [{"b": GROWTH, "e": end}]
    assert sql("SELECT status s FROM billing_disputes") == [{"s": "open"}]
    assert plan(user) == ("growth", "paid", False)

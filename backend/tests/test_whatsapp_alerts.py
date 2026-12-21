"""WhatsApp alerts: opt-in, the outbox, delivery reports, and the list of alerts. Twilio is simulated."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import httpx
import pytest

from app.core.twilio_security import compute_twilio_signature
from tests.conftest import alembic
from tests.test_google import connect, google, start, user  # noqa: F401
from tests.test_google_review_sync import at_google, stored, sync  # noqa: F401
from tests.test_google_reviews import linked, review  # noqa: F401
from tests.test_manual_reviews import add, body, owner  # noqa: F401
from tests.test_review_analytics import ago, at, imported  # noqa: F401
from tests.test_security_hardening import setting  # noqa: F401

SECRET = "Text of the customer"
STATUS = "/api/v1/webhooks/twilio/whatsapp/status"
ON = {"alerts_enabled": True}


class Messages:
    """Answers like Twilio, or with whatever `answers` says next."""

    def __init__(self):
        self.sent, self.answers = [], []

    def handle(self, request):
        answer = self.answers.pop(0) if self.answers else 201
        if isinstance(answer, Exception):
            raise answer
        self.sent.append(dict(httpx.QueryParams(request.content.decode())))
        if isinstance(answer, int):
            answer = httpx.Response(answer, json={"sid": f"SM{len(self.sent)}", "status": "queued"} if answer == 201 else {"code": 1})
        return answer


@pytest.fixture
def twilio_api(owner, opt_in, monkeypatch):  # noqa: F811
    """`owner` has turned alerts on."""
    from app.core import whatsapp
    opt_in()
    fake = Messages()
    monkeypatch.setattr(whatsapp, "_build_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle)))
    return fake


@pytest.fixture
def alert(sql):
    def run():
        [row] = sql("SELECT * FROM whatsapp_review_alerts")
        return row
    return run


@pytest.fixture
def poll(client, sql):
    """What the server does every few seconds; `later`: as if the next attempt were due."""
    from app.core import whatsapp_outbox

    def run(later=True):
        if later:
            sql("UPDATE whatsapp_review_alerts SET next_attempt_at = now() - interval '1 second' WHERE next_attempt_at IS NOT NULL")
        client.portal.call(whatsapp_outbox.deliver_due)
    return run


@pytest.fixture
def shown(api, owner):  # noqa: F811
    """What the customer is told about the one alert."""
    def run():
        [item] = api("GET", "/reviews", owner).json()["items"]
        return item["whatsapp_alert"] and item["whatsapp_alert"]["status"]
    return run


@pytest.fixture
def report(client):
    def run(alert_id, status, sid="SM1", signed=True, **params):
        params = {"MessageSid": sid, "MessageStatus": status, **params}
        signature = compute_twilio_signature(f"http://testserver{STATUS}?alert={alert_id}", params, "test-auth-token")
        return client.post(f"{STATUS}?alert={alert_id}", content=urlencode(params), headers={
            "Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": signature if signed else "no"}).status_code
    return run


# --- Off unless both sides want it ------------------------------------------------------------


def test_off_by_default():
    from app.core.config import Settings
    assert Settings.model_fields["WHATSAPP_NOTIFICATIONS_ENABLED"].default is False


def test_nothing_is_sent_or_queued_while_switched_off(api, owner, add, twilio_api, sql, setting, poll, shown):  # noqa: F811
    setting(WHATSAPP_NOTIFICATIONS_ENABLED=False)
    add(owner, rating=1)
    assert sql("SELECT 1 FROM whatsapp_review_alerts") == [] and shown() is None
    settings = api("GET", "/settings/whatsapp", owner).json()
    assert (settings["alerts_enabled"], settings["alerts_available"]) == (True, False)
    test = api("POST", "/settings/whatsapp/test", owner, json={"phone_number": settings["phone_number"]})
    assert (test.status_code, test.json()["code"]) == (503, "WHATSAPP_DISABLED")
    # Switched on later: old news is not sent.
    setting(WHATSAPP_NOTIFICATIONS_ENABLED=True)
    poll()
    assert twilio_api.sent == []


def test_switching_off_stops_what_is_already_queued(owner, add, twilio_api, alert, poll, setting):  # noqa: F811
    twilio_api.answers = [429]
    add(owner, rating=1)
    setting(WHATSAPP_NOTIFICATIONS_ENABLED=False)
    poll()
    assert len(twilio_api.sent) == 1 and alert()["delivery_status"] == "QUEUED"


def test_no_alert_without_an_explicit_opt_in(api, owner, add, twilio, sql):  # noqa: F811
    sent = len(twilio.messages)
    add(owner, rating=1)
    api("PUT", "/settings/whatsapp", owner, json={"alert_template": "x"})
    add(owner, rating=1)
    assert api("GET", "/settings/whatsapp", owner).json()["alerts_enabled"] is False
    assert len(twilio.messages) == sent and sql("SELECT 1 FROM whatsapp_review_alerts") == []
    saved = api("PUT", "/settings/whatsapp", owner, json=ON).json()
    assert saved["alerts_enabled"] and saved["opted_in_at"]
    add(owner, rating=1)
    assert len(twilio.messages) == sent + 1
    assert api("PUT", "/settings/whatsapp", owner, json={"alerts_enabled": False}).json()["alerts_enabled"] is False
    add(owner, rating=1)
    assert len(twilio.messages) == sent + 1


def test_the_opt_in_is_for_one_number(api, owner, verify_phone, twilio_api, twilio, sql, monkeypatch):  # noqa: F811
    from app.core import whatsapp
    monkeypatch.setattr(whatsapp, "_build_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(twilio.handle)))
    new = "+919000000001"
    token = verify_phone(new)
    saved = api("PUT", "/settings/whatsapp", owner, json={"phone_number": new, "phone_verification_token": token}).json()
    assert (saved["phone_number"], saved["alerts_enabled"]) == (new, False)
    assert api("PUT", "/settings/whatsapp", owner, json=ON).json()["alerts_enabled"] is True


def test_alerts_need_a_number(api, owner, sql):  # noqa: F811
    sql("UPDATE whatsapp_settings SET phone_number = NULL")
    answer = api("PUT", "/settings/whatsapp", owner, json=ON)
    assert (answer.status_code, answer.json()["code"]) == (422, "ALERT_PHONE_MISSING")


@pytest.mark.parametrize("word", ["STOP", " stop ", "Unsubscribe"])
def test_stop_turns_alerts_off_and_is_no_reply(client, api, owner, add, twilio_api, alert, sql, word):  # noqa: F811
    add(owner, rating=1)
    sql("UPDATE whatsapp_review_alerts SET alert_state = 'EDITING'")
    sql("UPDATE reviews SET action_status = 'EDITING'")
    phone = sql("SELECT phone FROM users")[0]["phone"]
    params = {"From": f"whatsapp:{phone}", "Body": word, "MessageSid": "SM-in"}
    url = "/api/v1/webhooks/twilio/whatsapp"
    signature = compute_twilio_signature(f"http://testserver{url}", params, "test-auth-token")
    assert client.post(url, data=params, headers={"X-Twilio-Signature": signature}).status_code == 200
    assert api("GET", "/settings/whatsapp", owner).json()["alerts_enabled"] is False
    assert sql("SELECT final_reply_text f FROM reviews")[0]["f"] is None
    assert "turned off" in twilio_api.sent[-1]["Body"]


# --- One event, one message ---------------------------------------------------------------------


def test_only_new_negative_manual_reviews(api, owner, body, add, twilio_api, sql):  # noqa: F811
    saved = add(owner, rating=5)
    changed = api("PUT", f"/reviews/{saved['id']}", owner, json=body(owner, rating=1, text="Bad"))
    assert changed.status_code == 200 and twilio_api.sent == []
    bad = add(owner, rating=1)
    for rating in (5, 1):
        api("PUT", f"/reviews/{bad['id']}", owner, json=body(owner, rating=rating, text="Bad"))
    assert len(twilio_api.sent) == 1


def test_google_reviews_never_send(linked, imported, opt_in, sql, poll, twilio):  # noqa: F811
    opt_in()
    sent = len(twilio.messages)
    imported(at(ago(days=1), starRating="ONE"))
    poll()
    assert len(twilio.messages) == sent and sql("SELECT 1 FROM whatsapp_review_alerts") == []


def test_parallel_workers_send_once(client, owner, add, twilio_api, alert):  # noqa: F811
    from app.core import whatsapp_outbox
    twilio_api.answers = [429]
    add(owner, rating=1)
    alert_id = alert()["id"]
    from sqlalchemy import text
    from app.core.database import engine

    async def race():
        async with engine.begin() as connection:
            await connection.execute(text("UPDATE whatsapp_review_alerts SET next_attempt_at = now()"))
        await asyncio.gather(*(whatsapp_outbox.deliver(alert_id) for _ in range(8)))
    client.portal.call(race)
    assert len(twilio_api.sent) == 2 and alert()["attempts"] == 2


def test_the_message_is_short_enough(owner, add, twilio_api, setting):  # noqa: F811
    setting(TWILIO_CONTENT_SID="")
    add(owner, rating=1, text="long\n" * 900)
    assert len(twilio_api.sent[0]["Body"]) <= 1600


# --- Failures --------------------------------------------------------------------------------------


@pytest.mark.parametrize("failure", [httpx.ConnectError("x"), httpx.ConnectTimeout("x"), 429])
def test_what_surely_was_not_sent_is_sent_later(owner, add, twilio_api, alert, poll, shown, failure):  # noqa: F811
    twilio_api.answers = [failure]
    assert add(owner, rating=1)["id"]
    assert (alert()["delivery_status"], alert()["attempts"], alert()["sent_at"], shown()) == ("QUEUED", 1, None, "queued")
    before = len(twilio_api.sent)
    poll(later=False)  # Not due yet
    assert len(twilio_api.sent) == before
    poll()
    poll()
    assert len(twilio_api.sent) == before + 1
    assert (alert()["delivery_status"], alert()["attempts"], shown()) == ("ACCEPTED", 2, "accepted")


def test_retries_end(owner, add, twilio_api, alert, poll, shown):  # noqa: F811
    twilio_api.answers = [429] * 10
    add(owner, rating=1)
    for _ in range(8):
        poll()
    assert (len(twilio_api.sent), alert()["delivery_status"], alert()["alert_state"], shown()) == (5, "FAILED", "EXPIRED", "failed")


@pytest.mark.parametrize("failure", [
    httpx.ReadTimeout("x"), httpx.RemoteProtocolError("x"), 500, 503, RuntimeError("x"), httpx.Response(201, json={}),
])
def test_what_may_have_been_sent_is_not_repeated(owner, add, twilio_api, alert, poll, shown, failure):  # noqa: F811
    twilio_api.answers = [failure]
    add(owner, rating=1)
    attempts = len(twilio_api.sent)
    poll()
    assert len(twilio_api.sent) == attempts
    # The conversation stays open: the message may be on the phone.
    assert (alert()["delivery_status"], alert()["alert_state"], shown()) == ("UNKNOWN", "OPEN", "unknown")


def test_a_refused_message_has_failed(owner, add, twilio_api, alert, poll, shown):  # noqa: F811
    twilio_api.answers = [httpx.Response(400, json={"code": 21211, "message": "The number +91 is invalid"})]
    add(owner, rating=1)
    poll()
    assert (alert()["delivery_status"], alert()["error_code"], len(twilio_api.sent), shown()) == ("FAILED", "21211", 1, "failed")


def test_a_worker_that_died_while_sending(owner, add, twilio_api, alert, poll, shown, sql):  # noqa: F811
    add(owner, rating=1)
    sql("UPDATE whatsapp_review_alerts SET delivery_status = 'SENDING', last_attempt_at = now() - interval '1 minute'")
    poll()
    assert alert()["delivery_status"] == "SENDING"
    sql("UPDATE whatsapp_review_alerts SET last_attempt_at = now() - interval '6 minutes'")
    poll()
    assert (alert()["delivery_status"], len(twilio_api.sent), shown()) == ("UNKNOWN", 1, "unknown")


@pytest.mark.parametrize("change,reason", [
    ("UPDATE whatsapp_settings SET opted_in_phone = NULL", "OPTED_OUT"),
    ("UPDATE whatsapp_settings SET phone_number = '+919000000009'", "OPTED_OUT"),
    ("UPDATE reviews SET action_status = 'SKIPPED'", "ALREADY_HANDLED"),
    ("UPDATE reviews SET rating = 5, sentiment = 'Positive'", "NOT_NEGATIVE"),
    ("UPDATE users SET trial_ends_at = now() - interval '1 day'", "NOT_IN_PLAN"),
    ("UPDATE whatsapp_review_alerts SET created_at = now() - interval '25 hours'", "TOO_OLD"),
])
def test_checked_again_before_sending(owner, add, twilio_api, alert, poll, shown, sql, change, reason):  # noqa: F811
    twilio_api.answers = [429]
    add(owner, rating=1)
    sql(change)
    poll()
    assert len(twilio_api.sent) == 1
    assert (alert()["delivery_status"], alert()["error_code"], alert()["alert_state"], shown()) == ("CANCELLED", reason, "EXPIRED", "not_sent")


def test_logs_have_no_personal_data(owner, add, twilio_api, poll, sql, caplog):  # noqa: F811
    caplog.set_level("INFO")
    phone = sql("SELECT phone FROM users")[0]["phone"]
    twilio_api.answers = [RuntimeError(f"{phone} {SECRET}"), 201, httpx.Response(400, json={"code": 1, "message": f"{phone} {SECRET}"})]
    for _ in range(3):
        add(owner, rating=1, text=SECRET, reviewer_name="Private Person")
    assert "WhatsApp alert" in caplog.text
    for private in (phone, phone[3:], SECRET, "Private Person"):
        assert private not in caplog.text


# --- Delivery reports -------------------------------------------------------------------------------


def test_a_report_is_requested_only_with_an_address(owner, add, twilio_api, setting, alert, sql):  # noqa: F811
    add(owner, rating=1)
    assert "StatusCallback" not in twilio_api.sent[0]
    sql("DELETE FROM whatsapp_review_alerts")
    setting(TWILIO_STATUS_CALLBACK_URL="https://api.example.com/status")
    add(owner, rating=1)
    assert twilio_api.sent[1]["StatusCallback"] == f"https://api.example.com/status?alert={alert()['id']}"


def test_delivered_only_after_the_report(owner, add, twilio_api, alert, report, shown):  # noqa: F811
    add(owner, rating=1)
    assert shown() == "accepted"
    number = alert()["id"]
    assert report(number, "sent") == 204 and shown() == "accepted"
    assert report(number, "delivered") == 204 and shown() == "delivered" and alert()["delivered_at"]
    for late in ("sent", "queued", "failed", "nonsense"):
        assert report(number, late) == 204 and shown() == "delivered"


def test_a_report_of_a_failure(owner, add, twilio_api, alert, report, shown):  # noqa: F811
    add(owner, rating=1)
    assert report(alert()["id"], "undelivered", ErrorCode="63016") == 204
    assert (alert()["error_code"], alert()["alert_state"], shown()) == ("63016", "EXPIRED", "failed")


def test_a_report_settles_an_unknown_delivery(owner, add, twilio_api, alert, report, shown):  # noqa: F811
    twilio_api.answers = [httpx.ReadTimeout("x")]
    add(owner, rating=1)
    report(alert()["id"], "delivered", sid="SM-late")
    assert (alert()["twilio_message_sid"], shown()) == ("SM-late", "delivered")


def test_reports_must_be_genuine_and_fit(owner, add, twilio_api, alert, report, shown, client):  # noqa: F811
    add(owner, rating=1)
    number = alert()["id"]
    assert report(number, "delivered", signed=False) == 403
    assert report(number, "delivered", sid="SM-other") == 204
    assert report(number + 1, "delivered") == 204
    assert report("1x", "delivered") == report("9" * 20, "delivered") == report(number, "delivered", sid="") == 400
    assert shown() == "accepted"


def test_behind_a_proxy_the_public_address_is_signed(owner, add, twilio_api, alert, client, setting, shown):  # noqa: F811
    public = "https://api.example.com/hook/status"
    setting(TWILIO_STATUS_CALLBACK_URL=public)
    add(owner, rating=1)
    number, params = alert()["id"], {"MessageSid": "SM1", "MessageStatus": "read"}
    signature = compute_twilio_signature(f"{public}?alert={number}", params, "test-auth-token")
    assert client.post(f"{STATUS}?alert={number}", data=params, headers={"X-Twilio-Signature": signature}).status_code == 204
    assert shown() == "delivered"


# --- The list of alerts -----------------------------------------------------------------------------


@pytest.fixture
def alerts(api):
    def run(token, **params):
        response = api("GET", "/reviews/alerts/negative", token, params=params)
        assert response.status_code == 200, response.text
        return response.json()
    return run


def test_alerts_page_by_page(api, owner, add, alerts):  # noqa: F811
    ids = [add(owner, rating=1 + i % 2)["id"] for i in range(5)]
    add(owner, rating=5)
    pages = [alerts(owner, page=n, page_size=2) for n in (1, 2, 3)]
    assert [r["id"] for p in pages for r in p["items"]] == ids[::-1]
    assert [(p["has_next"], p["total"]) for p in pages] == [(True, 5), (True, 5), (False, 5)]
    assert [r["id"] for r in alerts(owner, sort="oldest")["items"]] == ids
    assert [r["rating"] for r in alerts(owner, sort="rating")["items"]] == [1, 1, 1, 2, 2]
    api("PUT", f"/reviews/{ids[0]}/action", owner, json={"action": "SKIP"})
    assert alerts(owner, undecided=True)["total"] == 4
    assert [r["id"] for r in alerts(owner, undecided=False)["items"]] == [ids[0]]
    for bad in ({"page": 0}, {"page_size": 101}, {"sort": "x"}, {"source": "x"}):
        assert api("GET", "/reviews/alerts/negative", owner, params=bad).status_code == 422, bad


def test_alerts_have_no_total_with_google_reviews(linked, imported, add, alerts):  # noqa: F811
    imported(at(ago(days=1), starRating="ONE"), at(ago(days=2), "r2", starRating="TWO"))
    add(linked, rating=1)
    assert (len(alerts(linked)["items"]), alerts(linked)["total"], alerts(linked, undecided=True)["total"]) == (3, None, None)
    assert (alerts(linked, source="google")["total"], alerts(linked, source="manual")["total"]) == (None, 1)


# --- Migration --------------------------------------------------------------------------------------


def test_existing_customers_and_alerts(api, owner, add, twilio_api, sql, poll):  # noqa: F811
    """Nobody is opted in by the migration, and no old alert is sent again."""
    for _ in range(2):
        add(owner, rating=1)
    sql("UPDATE whatsapp_review_alerts SET sent_at = NULL WHERE id = (SELECT max(id) FROM whatsapp_review_alerts)")
    alembic("downgrade", "e5a9c2d7f1b4")
    alembic("upgrade", "head")
    rows = sql("SELECT delivery_status, event, next_attempt_at FROM whatsapp_review_alerts ORDER BY id")
    assert [tuple(r.values()) for r in rows] == [("ACCEPTED", None, None), ("UNKNOWN", None, None)]
    poll()
    assert len(twilio_api.sent) == 2
    assert api("GET", "/settings/whatsapp", owner).json()["alerts_enabled"] is False


def test_one_alert_per_review_and_event(owner, add, twilio_api, sql):  # noqa: F811
    from sqlalchemy.exc import IntegrityError
    add(owner, rating=1)
    with pytest.raises(IntegrityError):
        sql("INSERT INTO whatsapp_review_alerts (created_at, updated_at, review_id, business_id, recipient_phone, alert_state, "
            "delivery_status, attempts, event) SELECT now(), now(), review_id, business_id, recipient_phone, 'OPEN', 'QUEUED', 0, "
            "event FROM whatsapp_review_alerts")


def test_parallel_submissions_send_one_message(owner, add, twilio_api):  # noqa: F811
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda _: add(owner, rating=1, request_id="0b0e9d54-9f0a-4f7e-8c59-6b1df1c0a111"), range(6)))
    assert len(twilio_api.sent) == 1

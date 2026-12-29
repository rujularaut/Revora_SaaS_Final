"""Access control, decisions on published replies, webhooks, limits, leaks and the signup guard.

Google, Twilio and the AI providers are simulated; the database is temporary.
"""
import ast
import logging
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import pytest

from app.core.twilio_security import compute_twilio_signature
from tests.conftest import BACKEND, signup_body
from tests.test_google import connect, google, start, user  # noqa: F401
from tests.test_google_review_sync import at_google, stored, sync  # noqa: F401
from tests.test_google_reviews import linked, review  # noqa: F401
from tests.test_review_analytics import add_manual, ago, at, imported, replied  # noqa: F401

WEBHOOK = "/webhooks/twilio/whatsapp"
SECRET_TEXT = "Private words of a customer"


@pytest.fixture
def setting(monkeypatch):
    from app.core.config import settings
    return lambda **values: [monkeypatch.setattr(settings, name, value) for name, value in values.items()]


@pytest.fixture
def ai(monkeypatch):
    """Records every text that would be sent to an AI provider."""
    from app.routers import reviews
    from app.routers import settings as settings_router
    asked = []

    async def reply(**kwargs):
        asked.append(kwargs["review_text"])
        return {"reply": f"Draft {len(asked)}", "engine": "x", "model": "m", "tone": "Warm", "status": "generated"}

    monkeypatch.setattr(reviews, "generate_ai_reply", reply)
    monkeypatch.setattr(settings_router, "generate_ai_reply", reply)
    return asked


# --- AI and Google reviews ---------------------------------------------------------------------


def test_ai_never_gets_a_google_review(api, linked, imported, stored, ai):  # noqa: F811
    imported(at(ago(days=1), comment=SECRET_TEXT))
    before = stored()["r1"]
    response = api("POST", f"/reviews/{before['id']}/regenerate-ai", linked)
    assert (response.status_code, response.json()["code"]) == (403, "GOOGLE_REVIEW_AI_DISABLED")
    assert ai == [] and stored()["r1"] == before


def test_google_review_ai_pilot_is_exact_and_local_only(setting):
    from app.core.config import settings

    setting(
        GOOGLE_REVIEW_AI_ALLOWED=False,
        GOOGLE_REVIEW_AI_PILOT_ENABLED=True,
        GOOGLE_REVIEW_SYNC_ENABLED=False,
        GOOGLE_REVIEW_SYNC_PILOT_ENABLED=True,
        GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID=18,
        GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID=17,
    )
    assert settings.google_review_ai_enabled_for(18, 17)
    assert not settings.google_review_ai_enabled_for(19, 17)
    assert not settings.google_review_ai_enabled_for(18, 16)

    setting(GOOGLE_REVIEW_SYNC_ENABLED=True)
    assert not settings.google_review_ai_enabled_for(18, 17)
    setting(ENVIRONMENT="production")
    assert not settings.google_review_ai_enabled_for(18, 17)


def test_google_review_ai_pilot_configuration_preserves_global_flags():
    from pydantic import ValidationError
    from app.core.config import Settings

    config = {
        "_env_file": None,
        "DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test",
        "SECRET_KEY": "test-key-" + "x" * 32,
        "ENVIRONMENT": "development",
        "GOOGLE_REVIEW_AI_ALLOWED": False,
        "GOOGLE_REVIEW_AI_PILOT_ENABLED": True,
        "GOOGLE_REVIEW_SYNC_ENABLED": False,
        "GOOGLE_REVIEW_SYNC_PILOT_ENABLED": True,
        "GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID": 18,
        "GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID": 17,
    }

    pilot = Settings(**config)
    assert pilot.google_review_ai_enabled_for(18, 17)
    with pytest.raises(ValidationError):
        Settings(**{**config, "GOOGLE_REVIEW_AI_ALLOWED": True})
    with pytest.raises(ValidationError):
        Settings(**{**config, "GOOGLE_REVIEW_SYNC_ENABLED": True})


def test_google_review_ai_pilot_generates_without_customer_name_or_provider_fallback(
    api, linked, imported, stored, setting, monkeypatch
):
    from app.core.config import settings
    from app.routers import reviews

    imported(at(ago(days=1), comment=SECRET_TEXT))
    before = stored()["r1"]
    setting(
        GOOGLE_REVIEW_AI_ALLOWED=False,
        GOOGLE_REVIEW_AI_PILOT_ENABLED=True,
        GOOGLE_REVIEW_SYNC_ENABLED=False,
        GOOGLE_REVIEW_SYNC_PILOT_ENABLED=True,
        GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID=before["business_id"],
        GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID=before["location_id"],
    )
    calls = []

    async def generate(**kwargs):
        calls.append(kwargs)
        return {
            "reply": "Thank you for sharing your feedback.",
            "engine": "gemini",
            "model": "configured-model",
            "tone": "Professional",
            "status": "generated",
        }

    monkeypatch.setattr(reviews, "generate_ai_reply", generate)
    response = api("POST", f"/reviews/{before['id']}/regenerate-ai", linked)

    assert response.status_code == 200
    assert response.json()["ai_draft"] == "Thank you for sharing your feedback."
    assert response.json()["ai_suggestions_available"] is True
    assert settings.GOOGLE_REVIEW_AI_ALLOWED is False
    assert calls[0]["customer_name"] == ""
    assert calls[0]["allow_provider_fallback"] is False
    assert SECRET_TEXT in calls[0]["review_text"]


def test_google_review_ai_pilot_denies_a_different_location(api, linked, imported, stored, setting, ai):
    imported(at(ago(days=1), comment=SECRET_TEXT))
    before = stored()["r1"]
    setting(
        GOOGLE_REVIEW_AI_ALLOWED=False,
        GOOGLE_REVIEW_AI_PILOT_ENABLED=True,
        GOOGLE_REVIEW_SYNC_ENABLED=False,
        GOOGLE_REVIEW_SYNC_PILOT_ENABLED=True,
        GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID=before["business_id"],
        GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID=before["location_id"] + 1,
    )

    response = api("POST", f"/reviews/{before['id']}/regenerate-ai", linked)

    assert (response.status_code, response.json()["code"]) == (403, "GOOGLE_REVIEW_AI_DISABLED")
    assert ai == []


def test_ai_still_drafts_for_manual_reviews(api, linked, add_manual, ai):  # noqa: F811
    response = api("POST", f"/reviews/{add_manual()}/regenerate-ai", linked)
    assert response.status_code == 200 and response.json()["ai_draft"] == "Draft 2" and ai == ["x", "x"]


def test_ai_for_google_reviews_is_off_by_default():
    from app.core.config import Settings
    assert Settings.model_fields["GOOGLE_REVIEW_AI_ALLOWED"].default is False
    assert Settings.model_fields["GOOGLE_REVIEW_AI_PILOT_ENABLED"].default is False


def test_only_known_code_calls_the_ai():
    """A new caller has to be reviewed for Google reviews, and then added here."""
    callers = set()
    for path in (BACKEND / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and path.name not in ("ai.py", "gemini_client.py"):
                names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
                if names & {"generate_ai_reply", "analyze_review_sentiment", "gemini_client"}:
                    callers.add(node.name)
    assert callers == {"create_review", "regenerate_ai_reply", "preview_ai_generation"}


# --- Decisions -----------------------------------------------------------------------------------

GOOGLE_COLUMNS = ("google_posting_status", "google_posting_attempted_at", "google_posting_error", "google_posting_user_id",
                  "google_reply_text", "google_reply_updated_at", "google_reply_state", "google_reply_violation")


@pytest.fixture
def published(imported, stored, sql):  # noqa: F811
    """A review whose reply TickReply published, at the given stage."""
    def run(posting="POSTED", state="APPROVED"):
        imported(at(ago(days=2), **({"reviewReply": replied(ago(days=1), state)} if state else {})))
        sql("UPDATE reviews SET google_posting_status = :p, google_posting_attempted_at = now() - interval '1 day', "
            "google_posting_user_id = (SELECT min(id) FROM users), user_action = 'YES', action_status = 'APPROVED', "
            "reply_status = 'Approved', final_reply_text = 'Ours', ai_draft = 'Ours' WHERE google_review_id IS NOT NULL", p=posting)
        return stored()["r1"]
    return run


def decide(api, token, review_id, action, **body):
    return api("PUT", f"/reviews/{review_id}/action", token, json={"action": action, **body})


def bulk(api, token, ids, action):
    return api("POST", "/reviews/bulk-action", token, json={"review_ids": ids, "action": action})


@pytest.mark.parametrize("posting,state,stage", [
    ("POSTED", "APPROVED", "PUBLISHED"), ("POSTED", None, "PUBLISHED"), ("POSTED", "PENDING", "UNCONFIRMED"),
    ("PENDING", None, "UNCONFIRMED"),
])
def test_no_decision_changes_a_published_reply(api, linked, published, stored, posting, state, stage):  # noqa: F811
    before = published(posting, state)
    for action, body in (("SKIP", {}), ("EDIT", {"reply_text": "Other"}), ("YES", {"reply_text": "Other"})):
        response = decide(api, linked, before["id"], action, **body)
        assert (response.status_code, response.json()["code"]) == (409, "REPLY_ALREADY_PUBLISHED")
    result = bulk(api, linked, [before["id"]], "SKIP").json()
    assert (result["updated"], result["already_published"]) == (0, 1) and "already sent to Google" in result["message"]
    # The decision that led to it can be repeated; it changes nothing either.
    assert decide(api, linked, before["id"], "YES").json()["reply_stage"] == stage
    assert decide(api, linked, before["id"], "YES", reply_text="Ours").status_code == 200
    assert bulk(api, linked, [before["id"]], "YES").json()["unchanged"] == 1
    assert stored()["r1"] == before


@pytest.mark.parametrize("posting,state", [("FAILED", None), ("POSTED", "REJECTED")])
def test_a_failed_or_rejected_reply_can_be_replaced(api, linked, published, stored, posting, state):  # noqa: F811
    before = published(posting, state)
    assert decide(api, linked, before["id"], "YES").json()["reply_stage"] == "APPROVED"
    after = stored()["r1"]
    # Only the state of our next attempt starts anew. What happened stays recorded.
    assert {c: after[c] for c in GOOGLE_COLUMNS} == {**{c: before[c] for c in GOOGLE_COLUMNS}, "google_posting_status": "NOT_CONNECTED"}


@pytest.mark.parametrize("action,body", [("YES", {}), ("EDIT", {"reply_text": "Mine"}), ("SKIP", {})])
def test_repeating_a_decision_changes_nothing(api, linked, add_manual, sql, action, body):  # noqa: F811
    review_id = add_manual()
    first = decide(api, linked, review_id, action, **body)
    assert first.status_code == 200
    before = sql("SELECT * FROM reviews")
    assert decide(api, linked, review_id, action, **body).json() == first.json()
    assert sql("SELECT * FROM reviews") == before


def test_bulk_approval_keeps_the_users_own_words(api, linked, add_manual, sql):  # noqa: F811
    review_id = add_manual()
    decide(api, linked, review_id, "EDIT", reply_text="Mine")
    sql("UPDATE reviews SET ai_draft = 'Machine'")
    assert bulk(api, linked, [review_id], "YES").json()["unchanged"] == 1
    assert sql("SELECT final_reply_text f, action_status a FROM reviews") == [{"f": "Mine", "a": "EDITED"}]


def test_decisions_can_still_be_changed_before_publishing(api, linked, add_manual):  # noqa: F811
    review_id = add_manual()
    stages = [decide(api, linked, review_id, a, **b).json()["reply_stage"] for a, b in (
        ("SKIP", {}), ("YES", {}), ("EDIT", {"reply_text": "Mine"}), ("SKIP", {}))]
    assert stages == ["SKIPPED", "APPROVED", "EDITED", "SKIPPED"]


def test_publication_during_a_decision_wins(client, linked, imported, stored, sql):  # noqa: F811
    """The decision waits for the row and then sees that the reply was published meanwhile."""
    import asyncio

    import httpx

    from sqlalchemy import text

    from app.core.database import engine
    from app.main import app
    imported(at(ago(days=1)))
    review_id = stored()["r1"]["id"]

    async def race():
        async with engine.connect() as connection:
            await connection.execute(text(
                "UPDATE reviews SET google_posting_status = 'POSTED', google_posting_attempted_at = now()"))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as http:
                pending = asyncio.create_task(http.put(
                    f"/api/v1/reviews/{review_id}/action", json={"action": "SKIP"},
                    headers={"Authorization": f"Bearer {linked}"}))
                await asyncio.sleep(0.5)
                assert not pending.done()
                await connection.commit()
                return await pending

    assert client.portal.call(race).status_code == 409
    assert stored()["r1"]["google_posting_status"] == "POSTED"


# --- Bulk --------------------------------------------------------------------------------------------


def test_bulk_requests_are_bounded_and_strict(api, linked, add_manual):  # noqa: F811
    review_id = add_manual()
    for ids, action in (([], "YES"), (list(range(1, 202)), "YES"), ([review_id], "POST"), ([review_id], "yes"), ([2**31], "YES"), ([0], "YES")):
        assert bulk(api, linked, ids, action).status_code == 422
    assert bulk(api, linked, [review_id] * 3, "YES").json()["updated"] == 1


def test_parallel_bulk_decisions_do_not_deadlock(api, linked, add_manual, sql):  # noqa: F811
    ids = [add_manual(f"Person {i}") for i in range(12)]
    with ThreadPoolExecutor(6) as pool:
        answers = list(pool.map(lambda n: bulk(api, linked, ids[::-1] if n % 2 else ids, "SKIP" if n % 3 else "YES"), range(12)))
    assert {a.status_code for a in answers} == {200}
    # Each request applied to all or none: whichever was last decided about every review.
    assert len(sql("SELECT DISTINCT action_status FROM reviews")) == 1


# --- Who may do what --------------------------------------------------------------------------------

PUBLIC = {
    ("GET", "/"), ("GET", "/api/v1/health"), ("GET", "/api/v1/auth/signup-status"),
    ("POST", "/api/v1/auth/send-otp"), ("POST", "/api/v1/auth/verify-otp"), ("POST", "/api/v1/auth/signup"),
    ("POST", "/api/v1/auth/dev-signup"), ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/forgot-password"),
    ("POST", "/api/v1/auth/reset-password"),
    ("POST", "/api/v1/auth/logout"),  # also works after the session has ended
    ("POST", "/api/v1/billing/webhook"),  # checks Razorpay's signature
    ("POST", f"/api/v1{WEBHOOK}"),  # needs Twilio's signature
    ("POST", f"/api/v1{WEBHOOK}/status"),  # needs it too
}


def routes():
    from fastapi.routing import APIRoute
    from app.main import app
    found = set()
    for item in app.routes:
        # Newer FastAPI versions keep included routers as such, and their routes without our prefix.
        for route in getattr(item, "original_router", app).routes if hasattr(item, "original_router") else [item]:
            if isinstance(route, APIRoute):
                path = route.path if route.path == "/" or route.path.startswith("/api/v1") else f"/api/v1{route.path}"
                found |= {(method, path) for method in route.methods}
    return found


def fill(path):
    return "/".join("1" if part.startswith("{") else part for part in path.split("/"))


def test_every_other_endpoint_needs_a_session(client):
    checked = routes() - PUBLIC
    assert len(checked) > 45 and PUBLIC <= routes()
    for method, path in checked:
        for headers in ({}, {"Authorization": "Bearer forged.token.here"}):
            assert client.request(method, fill(path), headers=headers).status_code == 401, (method, path)


def test_every_admin_endpoint_refuses_ordinary_users(client, make_user):
    headers = {"Authorization": f"Bearer {make_user()}"}
    paths = [(m, p) for m, p in routes() if p.startswith("/api/v1/admin")]
    assert len(paths) > 12
    for method, path in paths:
        assert client.request(method, fill(path), headers=headers, json={}).status_code == 403, (method, path)


def test_a_business_cannot_reach_anything_of_another(api, linked, imported, add_manual, make_user, stored, sql):  # noqa: F811
    imported(at(ago(days=1), comment=SECRET_TEXT))
    add_manual("Manual person")
    offer = api("POST", "/offers", linked, json={"title": "Offer", "code": "CODE1"}).json()["id"]
    api("POST", "/support/tickets", linked, json={"subject": "Help", "description": SECRET_TEXT})
    sql("INSERT INTO billing_invoices (created_at, updated_at, invoice_number, user_id, plan_name, plan_slug, billing_cycle, "
        "currency, amount, discount_amount, payment_method, status) SELECT now(), now(), 'I-1', min(id), 'P', 'p', 'monthly', "
        "'INR', 1, 0, 'x', 'Paid' FROM users")
    ids = [r["id"] for r in sql("SELECT id FROM reviews")]
    location = sql("SELECT location_id l FROM google_location_links")[0]["l"]
    invoice = sql("SELECT id FROM billing_invoices")[0]["id"]
    tables = ("reviews", "locations", "offers", "google_location_links", "billing_invoices")
    before = {t: sql(f"SELECT * FROM {t} WHERE id > 0 ORDER BY id") for t in tables}
    stranger = make_user("stranger@example.com")
    own_location = sql("SELECT max(id) m FROM locations")[0]["m"]

    for method, path, body in (
        *(("PUT", f"/reviews/{i}/action", {"action": "SKIP"}) for i in ids),
        *(("POST", f"/reviews/{i}/regenerate-ai", None) for i in ids),
        *(("GET", f"/reviews/{i}", None) for i in ids),
        *(("DELETE", f"/reviews/{i}", None) for i in ids),
        *(("PUT", f"/reviews/{i}", {"location_id": own_location, "reviewer_name": "Forged", "source": "in_person",
                                    "not_from_google": True, "rating": 1}) for i in ids),
        ("POST", "/reviews", {"location_id": location, "reviewer_name": "Forged", "source": "in_person", "not_from_google": True, "rating": 1}),
        ("PUT", f"/locations/{location}", {"name": "Taken"}), ("DELETE", f"/locations/{location}", None),
        ("PUT", f"/offers/{offer}", {"title": "Taken"}), ("PATCH", f"/offers/{offer}/toggle", None), ("DELETE", f"/offers/{offer}", None),
        ("GET", f"/billing/invoices/{invoice}/pdf", None),
        ("DELETE", f"/google/links/{location}", None), ("POST", f"/google/links/{location}/sync-reviews", None),
    ):
        response = api(method, path, stranger, json=body)
        assert response.status_code == 404, (method, path, response.text)
    assert bulk(api, stranger, ids, "SKIP").json()["updated"] == 0
    for path in ("/reviews", f"/reviews?location_id={location}", "/reviews/alerts/negative",
                 f"/reviews/alerts/negative?location_id={location}"):
        assert (api("GET", path, stranger).json()["items"], api("GET", path, stranger).json()["total"]) == ([], 0)
    for path in ("/support/tickets", "/billing/invoices", "/offers"):
        assert api("GET", path, stranger).json() == [], path
    assert [l["id"] for l in api("GET", "/locations", stranger).json()] == [own_location]
    assert SECRET_TEXT not in api("GET", "/analytics/overview", stranger).text
    after = {t: sql(f"SELECT * FROM {t} WHERE id > 0 ORDER BY id") for t in tables}
    after["locations"] = [l for l in after["locations"] if l["id"] != own_location]
    assert after == before


def test_ids_out_of_range_are_refused_and_do_not_crash(api, user):  # noqa: F811
    for method, path in (("PUT", "/reviews/{}/action"), ("PUT", "/locations/{}"), ("DELETE", "/offers/{}"),
                         ("GET", "/billing/invoices/{}/pdf"), ("DELETE", "/google/links/{}")):
        for bad in (2**31, 0, -1):
            assert api(method, path.format(bad), user, json={"action": "SKIP"}).status_code == 422


# --- Administrators ------------------------------------------------------------------------------------


@pytest.fixture
def admin(make_user, sql):
    token = make_user("admin@example.com")
    sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")
    return token


def test_admins_see_no_customer_content(api, linked, imported, add_manual, admin):  # noqa: F811
    imported(at(ago(days=1), comment=SECRET_TEXT, reviewer={"displayName": "Private Person"},
                reviewReply={"comment": "Private answer", "updateTime": ago(hours=1)}))
    add_manual("Manual Person")
    rows = api("GET", "/admin/reviews", admin).json()
    assert {r["source"] for r in rows} == {"Google", "Manual"}
    assert set(rows[0]) == {"id", "location", "source", "rating", "replyStage", "date"}
    for method, path in routes():
        if method == "GET" and path.startswith("/api/v1/admin"):
            answer = api("GET", path.removeprefix("/api/v1"), admin)
            assert answer.status_code == 200
            for private in (SECRET_TEXT, "Private Person", "Private answer", "Manual Person", "hashed_password", "session_key", "encrypted"):
                assert private not in answer.text, path


def test_suspension_is_repeatable_and_ends_sessions_for_good(api, admin, make_user, sql):
    token = make_user()
    user_id = api("GET", "/auth/me", token).json()["id"]
    for _ in range(2):
        assert api("PUT", f"/admin/users/{user_id}/status?active=false", admin).json()["is_active"] is False
    assert api("GET", "/auth/me", token).status_code == 401
    assert api("PUT", f"/admin/users/{user_id}/status?active=true", admin).json()["is_active"] is True
    assert api("GET", "/auth/me", token).status_code == 401


def test_admins_cannot_lock_themselves_out(api, admin):
    own = api("GET", "/auth/me", admin).json()["id"]
    assert api("PUT", f"/admin/users/{own}/status", admin).status_code == 400
    assert api("GET", "/auth/me", admin).status_code == 200


def test_signing_up_with_the_admin_address_gives_no_rights(client, make_user, setting, sql):
    from app.core.bootstrap import ensure_development_admin
    from app.core.database import AsyncSessionLocal
    setting(ADMIN_EMAIL="wanted@example.com", ADMIN_PASSWORD="Some-pass-1")
    make_user("wanted@example.com")

    async def start_backend():
        async with AsyncSessionLocal() as db:
            await ensure_development_admin(db)
    client.portal.call(start_backend)
    assert sql("SELECT role::text r FROM users") == [{"r": "USER"}]


def test_coupons_cannot_raise_a_price(api, admin):
    for percent in (-10, 100, 101):
        body = {"code": "XYZ", "discount_text": "x", "discount_percent": percent}
        assert api("POST", "/admin/coupons", admin, json=body).status_code == 422


# --- WhatsApp webhook -------------------------------------------------------------------------------------


@pytest.fixture
def phone(sql, linked):  # noqa: F811
    return sql("SELECT phone FROM users")[0]["phone"]


@pytest.fixture
def alert(add_manual, sql, opt_in):  # noqa: F811
    """A bad manual review with an open alert; returns the review id."""
    def run(sid="SM-alert"):
        opt_in()
        review_id = add_manual("Unhappy", rating=1)
        sql("UPDATE whatsapp_review_alerts SET twilio_message_sid = :s WHERE review_id = :r", s=sid, r=review_id)
        return review_id
    return run


@pytest.fixture
def incoming(client, phone):
    """What Twilio would post, correctly signed unless told otherwise."""
    count = iter(range(1, 1000))

    def run(button=None, text="", sid=None, answers=None, url=f"http://testserver/api/v1{WEBHOOK}", headers=None, sender=None):
        params = {"From": f"whatsapp:{sender or phone}", "Body": text, "MessageSid": f"SM-in-{next(count)}" if sid is None else sid}
        if button:
            params["ButtonPayload"] = f"review_{button}"
        if answers:
            params["OriginalRepliedMessageSid"] = answers
        signature = compute_twilio_signature(url, params, "test-auth-token")
        return client.post(f"/api/v1{WEBHOOK}", content=urlencode(params), headers={
            "Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": signature, **(headers or {})})
    return run


@pytest.fixture
def state(sql):
    return lambda review_id: sql("SELECT action_status s FROM reviews WHERE id = :i", i=review_id)[0]["s"]


@pytest.mark.parametrize("signature", [None, "", "wrong", "ungültig"])
def test_unsigned_messages_are_refused(incoming, alert, state, sql, twilio, signature):
    review_id = alert()
    sent = len(twilio.messages)
    headers = {"X-Twilio-Signature": signature.encode("latin-1") if signature else ""}
    assert incoming("yes", headers=headers).status_code == 403
    assert state(review_id) == "WAITING" and len(twilio.messages) == sent
    assert sql("SELECT * FROM webhook_messages") == []


def test_signature_covers_the_content(client, incoming, phone):
    params = {"From": f"whatsapp:{phone}", "MessageSid": "SM1", "Body": "a"}
    signature = compute_twilio_signature(f"http://testserver/api/v1{WEBHOOK}", params, "test-auth-token")
    answer = client.post(f"/api/v1{WEBHOOK}", data={**params, "Body": "b"}, headers={"X-Twilio-Signature": signature})
    assert answer.status_code == 403


def test_without_an_auth_token_nothing_is_accepted(incoming, setting):
    setting(TWILIO_AUTH_TOKEN="")
    assert incoming("yes").status_code == 403


def test_validation_cannot_be_switched_off_on_a_server(incoming, alert, state, setting):
    review_id = alert()
    setting(TWILIO_WEBHOOK_VALIDATE=False, ENVIRONMENT="production")
    assert incoming("yes", headers={"X-Twilio-Signature": ""}).status_code == 403
    assert state(review_id) == "WAITING"


def test_signature_of_the_public_address_behind_a_proxy(incoming, alert, state, setting):
    review_id, public = alert(), "https://api.tickreply-server.com/hook"
    assert incoming("yes", url=public).status_code == 403
    setting(TWILIO_WEBHOOK_URL=public)
    assert incoming("yes", url=public).status_code == 200
    assert state(review_id) == "APPROVED"


def test_oversized_and_unreadable_requests(client, incoming):
    for content in (b"Body=" + b"x" * 70_000, b"\xff\xfe", b"&".join(b"a%d=1" % i for i in range(300))):
        assert client.post(f"/api/v1{WEBHOOK}", content=content).status_code == 400
    assert incoming("yes", sid="").status_code == 400


def test_a_repeated_delivery_has_no_effect(api, linked, incoming, alert, state, sql, twilio):  # noqa: F811
    first, second = alert("SM-a"), alert("SM-b")
    sent = len(twilio.messages)
    assert incoming("yes", sid="SM-same", answers="SM-a").status_code == 200
    for _ in range(3):
        assert incoming("yes", sid="SM-same", answers="SM-a").status_code == 200
        # Without the reference, a second application would hit the other review.
        assert incoming("yes", sid="SM-same").status_code == 200
    assert (state(first), state(second)) == ("APPROVED", "WAITING")
    assert len(twilio.messages) == sent + 1
    assert [dict(r)["message_id"] for r in sql("SELECT * FROM webhook_messages")] == ["SM-same"]


def test_parallel_deliveries_are_applied_once(incoming, alert, twilio, sql):
    alert()
    sent = len(twilio.messages)
    with ThreadPoolExecutor(6) as pool:
        assert {a.status_code for a in pool.map(lambda _: incoming("skip", sid="SM-same"), range(6))} == {200}
    assert len(twilio.messages) == sent + 1
    assert len(sql("SELECT 1 FROM webhook_messages")) == 1


def test_a_failed_message_can_be_delivered_again(incoming, alert, state, monkeypatch, caplog, phone):
    from app.routers import webhooks
    review_id, working = alert(), webhooks.handle_incoming_message

    async def broken(db, message):
        await working(db, message)
        raise RuntimeError(f"{message['from']} {SECRET_TEXT}")
    monkeypatch.setattr(webhooks, "handle_incoming_message", broken)
    assert incoming("yes", sid="SM-same").status_code == 500
    assert state(review_id) == "WAITING"
    assert SECRET_TEXT not in caplog.text and phone not in caplog.text
    monkeypatch.setattr(webhooks, "handle_incoming_message", working)
    assert incoming("yes", sid="SM-same").status_code == 200
    assert state(review_id) == "APPROVED"


def test_a_button_acts_on_its_own_alert(incoming, alert, state, twilio):
    older, newer = alert("SM-old"), alert("SM-new")
    assert incoming("yes", answers="SM-old").status_code == 200
    assert (state(older), state(newer)) == ("APPROVED", "WAITING")
    # Pressed again, or belonging to something unknown: not transferred to the other one.
    incoming("skip", answers="SM-old")
    incoming("skip", answers="SM-unknown")
    assert (state(older), state(newer)) == ("APPROVED", "WAITING")


def test_nothing_is_guessed_between_two_alerts(incoming, alert, state, twilio):
    reviews = [alert("SM-1"), alert("SM-2")]
    incoming("yes")
    assert {state(r) for r in reviews} == {"WAITING"}
    assert "nothing was changed" in twilio.messages[-1]["Body"]


def test_edit_by_whatsapp(incoming, alert, state, sql):
    older, newer = alert("SM-1"), alert("SM-2")
    incoming("edit", answers="SM-2")
    incoming("edit", answers="SM-1")
    assert (state(older), state(newer)) == ("EDITING", "EDITING")
    incoming(text="My own words")  # for the one that was asked about last
    assert (state(older), state(newer)) == ("EDITED", "EDITING")
    assert sql("SELECT final_reply_text f FROM reviews WHERE id = :i", i=older)[0]["f"] == "My own words"


def test_the_dashboard_decision_closes_the_alert(api, linked, incoming, alert, state):  # noqa: F811
    first, second = alert("SM-1"), alert("SM-2")
    decide(api, linked, first, "SKIP")
    bulk(api, linked, [second], "SKIP")
    for sid in ("SM-1", "SM-2"):
        incoming("yes", answers=sid)
    assert (state(first), state(second)) == ("SKIPPED", "SKIPPED")


@pytest.mark.parametrize("change", [
    "UPDATE whatsapp_settings SET phone_number = '+919000000001'", "UPDATE users SET is_active = false",
])
def test_former_numbers_and_closed_accounts_decide_nothing(incoming, alert, state, sql, change):
    review_id = alert()
    sql(change)
    assert incoming("yes").status_code == 200
    assert state(review_id) == "WAITING"


def test_other_numbers_decide_nothing(incoming, alert, state):
    review_id = alert()
    incoming("yes", answers="SM-alert", sender="+919000000009")
    assert state(review_id) == "WAITING"


def test_whatsapp_cannot_change_a_published_reply(incoming, alert, published, sql):
    review_id = alert()
    published()
    sql("UPDATE whatsapp_review_alerts SET review_id = (SELECT id FROM reviews WHERE google_review_id = 'r1')")
    before = sql("SELECT * FROM reviews WHERE id <> :i", i=review_id)
    for button in ("skip", "edit", "yes"):
        sql("UPDATE whatsapp_review_alerts SET alert_state = 'OPEN'")
        assert incoming(button).status_code == 200
    after = sql("SELECT * FROM reviews WHERE id <> :i", i=review_id)
    assert [{**r, "whatsapp_action": None, "updated_at": None} for r in after] == [{**r, "updated_at": None} for r in before]


def test_answers_to_one_number_are_limited(incoming, twilio):
    sent = len(twilio.messages)
    for _ in range(33):
        assert incoming(text="hello").status_code == 200
    assert len(twilio.messages) == sent + 30


# --- Limits ----------------------------------------------------------------------------------------------


def test_ai_requests_are_limited_together(api, linked, add_manual, ai, sql):  # noqa: F811
    review_id = add_manual()
    preview = {"review_text": "Fine", "rating": 5}
    assert api("POST", "/settings/ai/preview", linked, json=preview).status_code == 200
    sql("UPDATE rate_limit_counters SET count = 60 WHERE count = 2")
    asked = len(ai)
    location = sql("SELECT min(location_id) l FROM reviews")[0]["l"]
    for path, body in (("/settings/ai/preview", preview), (f"/reviews/{review_id}/regenerate-ai", None)):
        response = api("POST", path, linked, json=body)
        assert response.status_code == 429 and int(response.headers["Retry-After"]) > 0
    # The customer's own review is saved all the same, without asking the AI.
    response = api("POST", "/reviews", linked, json={
        "location_id": location, "reviewer_name": "Somebody", "source": "in_person", "not_from_google": True, "rating": 5})
    assert (response.status_code, response.json()["ai_status"], response.json()["ai_draft"]) == (201, "failed", "")
    assert len(ai) == asked and len(sql("SELECT 1 FROM reviews")) == 2


def test_ai_limits_are_per_business(api, make_user, ai, sql):
    first, second = make_user("a@example.com"), make_user("b@example.com")
    preview = {"review_text": "Fine", "rating": 5}
    for _ in range(60):
        assert api("POST", "/settings/ai/preview", first, json=preview).status_code == 200
    assert api("POST", "/settings/ai/preview", first, json=preview).status_code == 429
    assert api("POST", "/settings/ai/preview", second, json=preview).status_code == 200


@pytest.mark.parametrize("method,path,body,maximum", [
    ("POST", "/support/tickets", {"subject": "Help", "description": "Please help"}, 10),
    ("POST", "/billing/razorpay/order", {"plan_slug": "growth"}, 20),
    ("POST", "/billing/quote", {"plan_slug": "growth", "coupon_code": "GUESS"}, 30),
    ("POST", "/google/oauth/start", None, 60),
])
def test_expensive_requests_are_limited(api, user, google, method, path, body, maximum):  # noqa: F811
    codes = [api(method, path, user, json=body).status_code for _ in range(maximum + 1)]
    assert 429 not in codes[:-1] and codes[-1] == 429


def test_long_texts_are_refused_before_the_ai(api, linked, ai):  # noqa: F811
    long = "x" * 5001
    assert api("POST", "/settings/ai/preview", linked, json={"review_text": long}).status_code == 422
    assert api("POST", "/reviews", linked, json={"location_id": 1, "reviewer_name": "Ann", "source": "in_person", "not_from_google": True, "rating": 1, "text": long}).status_code == 422
    assert ai == []


# --- Google sign-in --------------------------------------------------------------------------------------


def test_redirect_address_comes_from_the_configuration_only(api, user, google):  # noqa: F811
    from urllib.parse import parse_qs, urlsplit
    response = api("POST", "/google/oauth/start?redirect_uri=https://evil.example/", user,
                   json={"redirect_uri": "https://evil.example/"},
                   headers={"Host": "evil.example", "X-Forwarded-Host": "evil.example"})
    query = parse_qs(urlsplit(response.json()["authorization_url"]).query)
    assert query["redirect_uri"] == ["http://frontend.test/"]


def test_state_is_stored_hashed_and_lives_ten_minutes(start, user, sql):  # noqa: F811
    state = start(user)["state"]
    row = sql("SELECT * FROM google_oauth_states")[0]
    assert len(row["state_hash"]) == 64 and state not in dict(row).values()
    assert row["expires_at"] - datetime.now(timezone.utc) <= timedelta(minutes=10)


def test_tokens_are_never_stored_or_returned_readable(api, linked, sql):  # noqa: F811
    from app.core.token_crypto import decrypt
    row = sql("SELECT * FROM google_connections")[0]
    for column in ("refresh_token_encrypted", "access_token_encrypted"):
        assert row[column].startswith("v1:") and decrypt(row[column]) not in str(dict(row))
        assert row[column] not in api("GET", "/google/status", linked).text


# --- Nothing leaks ---------------------------------------------------------------------------------------


def test_validation_errors_do_not_repeat_what_was_sent(api, make_user):
    token = make_user()
    for method, path, body in (
        ("POST", "/auth/login", {"email": "nope", "password": "Secret-pass-1"}),
        ("POST", "/auth/reset-password", {"token": "Secret-pass-1", "new_password": "short"}),
        ("PUT", "/auth/change-password", {"current_password": "Secret-pass-1" * 20, "new_password": "Secret-pass-1" * 9}),
    ):
        response = api(method, path, token, json=body)
        assert response.status_code == 422 and "Secret-pass-1" not in response.text
        assert set(response.json()["fields"][0]) == {"type", "loc", "msg"}


def test_database_errors_do_not_quote_the_row(api, linked, sql, caplog):  # noqa: F811
    # PostgreSQL answers a broken rule with the whole row.
    sql("ALTER TABLE support_tickets ADD CONSTRAINT ck_test_only CHECK (subject <> 'Private Person')")
    try:
        response = api("POST", "/support/tickets", linked, json={"subject": "Private Person", "description": SECRET_TEXT})
    finally:
        sql("ALTER TABLE support_tickets DROP CONSTRAINT ck_test_only")
    assert (response.status_code, response.json()["code"]) == (500, "INTERNAL_ERROR")
    for private in (SECRET_TEXT, "Private Person"):
        assert private not in response.text and private not in caplog.text
    assert "Database error in POST /support/tickets" in caplog.text


def test_errors_do_not_name_server_settings(api, make_user, setting, sql):
    token = make_user()
    setting(TWILIO_ACCOUNT_SID="")
    phone = sql("SELECT phone FROM users")[0]["phone"]
    test = api("POST", "/settings/whatsapp/test", token, json={"phone_number": phone})
    order = api("POST", "/billing/razorpay/order", token, json={"plan_slug": "growth"})
    assert test.json()["success"] is False and order.json()["code"] == "RAZORPAY_NOT_CONFIGURED"
    for answer in (test, order):
        assert not any(word in answer.text for word in (".env", "TWILIO_", "RAZORPAY_KEY", "SID"))


def test_failed_ai_and_payment_calls_log_no_content(client, monkeypatch, caplog, setting):
    from app.core import ai, gemini_client, razorpay_client

    async def fail(**_):
        raise RuntimeError(f"{SECRET_TEXT} key=abc")

    def refuse(*_, **__):
        raise RuntimeError(f"{SECRET_TEXT} key=abc")
    monkeypatch.setattr(gemini_client, "generate_reply", fail)
    monkeypatch.setattr(ai, "_build_client", refuse)
    monkeypatch.setattr(razorpay_client, "get_razorpay_client", refuse)
    setting(OPENAI_API_KEY="sk-test", RAZORPAY_KEY_ID="rzp_test_x", RAZORPAY_KEY_SECRET="x")
    caplog.set_level(logging.DEBUG)

    async def run():
        return await ai.generate_ai_reply(review_text=SECRET_TEXT, rating=1, customer_name="Private Person")
    assert client.portal.call(run)["status"] == "fallback"
    assert razorpay_client.fetch_razorpay_payment("pay_1") is None
    assert "RuntimeError" in caplog.text
    assert SECRET_TEXT not in caplog.text and "key=abc" not in caplog.text and "Private Person" not in caplog.text


def test_invoice_page_does_not_run_the_users_name(api, user, sql):  # noqa: F811
    sql("UPDATE users SET full_name = '<script>alert(1)</script>'")
    sql("INSERT INTO billing_invoices (created_at, updated_at, invoice_number, user_id, plan_name, plan_slug, billing_cycle, currency, "
        "amount, discount_amount, payment_method, status, coupon_applied) SELECT now(), now(), 'I-1', id, '<b>P</b>', 'p', 'monthly', "
        "'INR', 1, 1, '<i>x</i>', 'Paid', '<u>c</u>' FROM users")
    page = api("GET", f"/billing/invoices/{sql('SELECT id FROM billing_invoices')[0]['id']}/pdf", user).text
    assert "&lt;script&gt;" in page
    assert not any(tag in page for tag in ("<script>", "<b>P", "<i>x", "<u>c")) and "@tickreply.ai" not in page


# --- Signup guard ------------------------------------------------------------------------------------------

DOCUMENTS = {"TERMS_URL": "https://www.tickreply-legal.com/terms", "PRIVACY_URL": "https://www.tickreply-legal.com/privacy"}


def test_signup_works_in_development_without_claiming_documents(api, make_user):
    assert api("GET", "/auth/signup-status").json() == {"open": True, "terms_url": None, "privacy_url": None}
    make_user()


@pytest.mark.parametrize("documents", [
    {}, {"TERMS_URL": DOCUMENTS["TERMS_URL"]}, {"PRIVACY_URL": DOCUMENTS["PRIVACY_URL"]},
    {**DOCUMENTS, "TERMS_URL": DOCUMENTS["PRIVACY_URL"]},
    *({**DOCUMENTS, "TERMS_URL": bad} for bad in (
        "http://www.tickreply-legal.com/terms", "https://localhost/terms", "https://127.0.0.1/terms", "https://[::1]/terms",
        "https://example.com/terms", "https://terms.example/x", "https://terms.test/x", "javascript:alert(1)", "/terms", "TODO",
        "https://u:p@tickreply-legal.com/terms", "https://[broken", "   ")),
])
def test_public_signup_is_closed_without_valid_documents(api, make_user, verify_phone, setting, sql, twilio, documents):
    proof = verify_phone("+919876500099")
    token = make_user("existing@example.com")
    setting(ENVIRONMENT="production", TERMS_URL=None, PRIVACY_URL=None)
    setting(**documents)
    assert api("GET", "/auth/signup-status").json() == {"open": False, "terms_url": None, "privacy_url": None}
    body = {**signup_body("new@example.com", "+919876500099", proof), "accepted_documents": True}
    for path, data in (("/auth/signup", body), ("/auth/send-otp", {"phone": "+919876500098"})):
        response = api("POST", path, json=data)
        assert (response.status_code, response.json()["code"]) == (503, "SIGNUP_CLOSED")
    assert len(sql("SELECT 1 FROM users")) == 1
    # Existing customers still sign in and change their number.
    assert api("GET", "/auth/me", token).status_code == 200
    assert api("POST", "/auth/send-otp", token, json={"phone": "+919876500098"}).status_code == 200


def test_public_signup_with_documents_needs_agreement(api, verify_phone, setting):
    setting(ENVIRONMENT="production", **DOCUMENTS)
    assert api("GET", "/auth/signup-status").json() == {
        "open": True, "terms_url": DOCUMENTS["TERMS_URL"], "privacy_url": DOCUMENTS["PRIVACY_URL"]}
    body = signup_body("new@example.com", "+919876500099", verify_phone("+919876500099"))
    response = api("POST", "/auth/signup", json=body)
    assert (response.status_code, response.json()["code"]) == (400, "DOCUMENTS_NOT_ACCEPTED")
    assert api("POST", "/auth/signup", json={**body, "accepted_documents": True}).status_code == 201


# --- Startup ----------------------------------------------------------------------------------------------

PRODUCTION = {"ENVIRONMENT": "production", "FRONTEND_URL": "https://www.tickreply-app.com",
              "CORS_ORIGINS": '["https://www.tickreply-app.com"]', "SMTP_USER": "", "SMTP_PASSWORD": "",
              "GOOGLE_REVIEW_SYNC_ENABLED": "false"}


def load(code="", **env):
    code = "from app.core.config import settings as s\n" + (code or "print('started')")
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env={**os.environ, **env}, capture_output=True, text=True)


@pytest.mark.parametrize("override,name", [
    ({"ENVIRONMENT": "prod"}, "ENVIRONMENT"),
    ({**PRODUCTION, "TWILIO_WEBHOOK_VALIDATE": "false"}, "TWILIO_WEBHOOK_VALIDATE"),
    ({**PRODUCTION, "SECRET_KEY": "leak-me"}, "SECRET_KEY"),
    ({**PRODUCTION, "GOOGLE_REDIRECT_URI": "http://leak-me.com/"}, "GOOGLE_REDIRECT_URI"),
    ({**PRODUCTION, "TWILIO_WEBHOOK_URL": "http://leak-me.com/"}, "TWILIO_WEBHOOK_URL"),
    ({**PRODUCTION, "CORS_ORIGINS": '["*"]'}, "CORS_ORIGINS"),
])
def test_unsafe_servers_do_not_start(override, name):
    result = load(**override)
    assert result.returncode != 0 and name in result.stderr and "leak-me" not in result.stderr


def test_a_forgotten_environment_is_not_treated_as_local():
    code = """
import os
del os.environ["ENVIRONMENT"]
from app.core import config
config.Settings.model_config["env_file"] = None
print(config.Settings().is_local, config.Settings().signup_open)
os.environ["TWILIO_WEBHOOK_VALIDATE"] = "false"
try: config.Settings()
except ValueError: print("refused")
"""
    result = load(code)
    assert result.stdout.split() == ["False", "False", "refused"], result.stderr


def test_production_starts_with_signup_closed_and_without_api_docs():
    result = load("from app.main import app\nprint(s.signup_open, app.openapi_url, app.docs_url, app.redoc_url)\n"
                  "print([x for x in s.unconfigured_integrations() if 'TERMS_URL' in x] != [])", **PRODUCTION)
    assert result.stdout.split() == ["False", "None", "None", "None", "True"], result.stderr


def test_inactive_addresses_are_nowhere_in_the_project():
    project = BACKEND.parent
    names = [f"{name}@tickreply.ai" for name in ("hello", "support")]
    files = [p for root in (BACKEND / "app", project / "src") for p in root.rglob("*") if p.suffix in (".py", ".ts", ".tsx")]
    assert len(files) > 100
    for path in (*files, project / "index.html"):
        content = path.read_text(encoding="utf-8")
        assert "mailto:" not in content or path.parent.name == "test", path
        assert not any(name in content for name in names), path

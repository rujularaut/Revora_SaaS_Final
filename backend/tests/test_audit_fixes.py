"""Regression tests for the defects found in the Chunk 1 audit."""
import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.conftest import PASSWORD, session_of, signup_body

NEW_PHONE = "+14155550100"


def login(api, email="owner@example.com", password=PASSWORD):
    return api("POST", "/auth/login", json={"email": email, "password": password})


def me(api, token):
    return api("GET", "/auth/me", token)


# --- Sessions ------------------------------------------------------------------


def request_reset(api, emails):
    api("POST", "/auth/forgot-password", json={"email": "owner@example.com"})
    return emails[-1]["reset_url"].split("token=")[1]


def test_password_reset_ends_existing_sessions(api, make_user, emails):
    old = make_user()
    body = {"token": request_reset(api, emails), "new_password": "Changed-pass-2"}
    assert api("POST", "/auth/reset-password", json=body).status_code == 200
    assert me(api, old).status_code == 401
    assert me(api, session_of(login(api, password="Changed-pass-2"))).status_code == 200


def test_password_change_ends_other_sessions_only(api, make_user):
    current = make_user()
    other = session_of(login(api))
    response = api("PUT", "/auth/change-password", current,
                   json={"current_password": PASSWORD, "new_password": "Changed-pass-2"})
    assert me(api, other).status_code == me(api, current).status_code == 401
    assert me(api, session_of(response)).status_code == 200


def test_old_session_is_useless_after_the_database_is_recreated(api, make_user, sql):
    """The same user id must not be enough: a fresh database hands ids out again."""
    old = make_user("first@example.com")
    sql("TRUNCATE users, rate_limit_counters RESTART IDENTITY CASCADE")
    new = make_user("second@example.com")
    assert me(api, new).json()["id"] == 1
    assert me(api, old).status_code == 401


def test_parallel_use_of_one_reset_link_succeeds_once(api, make_user, emails):
    make_user()
    token = request_reset(api, emails)

    def use(n):
        return api("POST", "/auth/reset-password", json={"token": token, "new_password": f"Parallel-{n}"}).status_code

    with ThreadPoolExecutor(5) as pool:
        assert sorted(pool.map(use, range(5))) == [200, 400, 400, 400, 400]


def test_deactivation_ends_sessions_and_drops_google_tokens(api, make_user, sql):
    from app.core.token_crypto import encrypt
    token = make_user()
    business = sql("SELECT id FROM businesses")[0]["id"]
    sql("""INSERT INTO google_connections (created_at, updated_at, business_id, google_subject,
           refresh_token_encrypted, access_token_encrypted, access_token_expires_at, scopes, status, connected_at)
           VALUES (now(), now(), :b, 's', :t, :t, now(), '', 'connected', now())""", b=business, t="unreadable")
    assert encrypt("x") != "x"
    assert api("DELETE", "/auth/account", token).status_code == 200
    assert me(api, token).status_code == 401
    assert sql("SELECT * FROM google_connections") == []


def test_change_password_is_limited(api, make_user):
    token = make_user()
    body = {"current_password": "wrong", "new_password": "Changed-pass-2"}
    codes = [api("PUT", "/auth/change-password", token, json=body).status_code for _ in range(11)]
    assert codes == [400] * 10 + [429]


# --- Passwords ---------------------------------------------------------------------


def test_password_longer_than_bcrypt_allows_is_a_clear_error(api, verify_phone):
    body = signup_body("a@example.com", NEW_PHONE, verify_phone(NEW_PHONE))
    assert api("POST", "/auth/signup", json={**body, "password": "x" * 73}).status_code == 422
    assert api("POST", "/auth/signup", json={**body, "password": "é" * 37}).status_code == 422
    assert api("POST", "/auth/signup", json={**body, "password": "x" * 72}).status_code == 201
    assert login(api, "a@example.com", "x" * 100).status_code == 401


# --- Password reset email -------------------------------------------------------------


@pytest.mark.parametrize("email", ["owner@example.com", "nobody@example.com"])
def test_no_email_is_promised_without_smtp(api, make_user, emails, monkeypatch, email):
    from app.core.config import settings
    make_user()
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    response = api("POST", "/auth/forgot-password", json={"email": email})
    assert (response.status_code, response.json()["code"]) == (503, "EMAIL_NOT_CONFIGURED")
    assert emails == []


def test_name_cannot_inject_content_into_the_email(monkeypatch, caplog, capsys):
    from app.core import email as module
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self, context): assert context.verify_mode
        def login(self, *a): pass
        def sendmail(self, sender, to, message): sent.append(message)

    monkeypatch.setattr(module.smtplib, "SMTP", FakeSMTP)
    caplog.set_level("DEBUG")
    assert module.send_password_reset_email(
        to_email="victim@example.com", full_name='<a href="http://evil.test">Claim prize</a>\r\nBcc: x@evil.test',
        reset_url="http://frontend.test/#/reset-password?token=secret-token", token="secret-token")
    from email import message_from_string
    message = message_from_string(sent[0])
    html = message.get_payload()[1].get_payload(decode=True).decode()
    assert "<a href=\"http://evil.test" not in html and "&lt;a href" in html
    assert message["Bcc"] is None and message["Subject"] == "Reset your TickReply password"
    logs = caplog.text + "".join(capsys.readouterr())
    assert "secret-token" not in logs and "victim@example.com" not in logs


# --- Phone numbers ------------------------------------------------------------------------


def test_profile_phone_change_needs_proof(api, make_user, verify_phone):
    token = make_user()
    before = me(api, token).json()["phone"]
    refused = api("PUT", "/auth/profile", token, json={"phone": NEW_PHONE})
    assert (refused.status_code, refused.json()["code"]) == (400, "PHONE_NOT_VERIFIED")
    assert me(api, token).json()["phone"] == before

    proof = verify_phone(NEW_PHONE)
    body = {"phone": "+1 (415) 555-0100", "phone_verification_token": proof}
    assert api("PUT", "/auth/profile", token, json=body).json()["phone"] == NEW_PHONE


def test_profile_can_be_saved_without_changing_the_phone(api, make_user):
    token = make_user()
    phone = me(api, token).json()["phone"]
    response = api("PUT", "/auth/profile", token, json={"full_name": "New Name", "phone": phone})
    assert (response.status_code, response.json()["full_name"]) == (200, "New Name")


def test_alert_phone_change_needs_proof(api, make_user, verify_phone):
    token = make_user()
    assert api("PUT", "/settings/whatsapp", token, json={"phone_number": NEW_PHONE}).status_code == 400
    body = {"phone_number": NEW_PHONE, "phone_verification_token": verify_phone(NEW_PHONE)}
    assert api("PUT", "/settings/whatsapp", token, json=body).status_code == 200
    # Already saved, so later edits of other settings need no new code.
    assert api("PUT", "/settings/whatsapp", token, json={"phone_number": NEW_PHONE}).status_code == 200


def test_one_business_cannot_route_alerts_to_anothers_phone(api, make_user):
    """Otherwise a YES tapped by one tenant could approve the other tenant's review."""
    attacker, victim = make_user("a@example.com"), make_user("b@example.com")
    phone = me(api, victim).json()["phone"]
    assert api("PUT", "/settings/whatsapp", attacker, json={"phone_number": phone}).status_code == 400
    assert api("PUT", "/auth/profile", attacker, json={"phone": phone}).status_code == 400


def test_test_message_goes_only_to_own_number_and_is_limited(api, make_user, twilio):
    token = make_user()
    own = me(api, token).json()["phone"]
    twilio.messages.clear()
    assert api("POST", "/settings/whatsapp/test", token, json={"phone_number": NEW_PHONE}).status_code == 400
    assert twilio.messages == []
    codes = [api("POST", "/settings/whatsapp/test", token, json={"phone_number": own}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_webhook_confirmation_is_not_sent_as_the_alert_template(api, make_user, twilio, monkeypatch):
    from app.core import database
    from app.core.config import settings
    from app.routers import webhooks
    monkeypatch.setattr(settings, "TWILIO_WEBHOOK_VALIDATE", False)
    monkeypatch.setattr(webhooks, "AsyncSessionLocal", database.AsyncSessionLocal)
    api("POST", "/webhooks/twilio/whatsapp", data={"From": f"whatsapp:{NEW_PHONE}", "Body": "hello"})
    assert "ContentSid" not in twilio.messages[-1]
    assert twilio.messages[-1]["Body"]


def test_alert_template_placeholders_are_plain_text():
    from app.core.whatsapp_outbox import render_alert_template
    template = "{customer} {rating:>9999999999} {customer.__class__} {unknown}"
    assert render_alert_template(template, customer="Ann", rating="1") == (
        "Ann {rating:>9999999999} {customer.__class__} {unknown}"
    )


# --- Rate limits -------------------------------------------------------------------------------


def test_one_address_cannot_lock_a_user_out_everywhere(api, make_user, sql):
    make_user()
    for _ in range(100):
        login(api, password="wrong")
    from app.core.rate_limit import _key
    used = sql("SELECT count FROM rate_limit_counters WHERE key = :k", k=_key("login-email", "owner@example.com"))
    assert used[0]["count"] <= 10


def test_parallel_requests_cannot_exceed_a_limit(client):
    from fastapi import HTTPException
    from app.core.rate_limit import enforce

    async def attempt():
        try:
            await enforce(("race", "x", 10, 60))
            return True
        except HTTPException:
            return False

    async def run():
        return await asyncio.gather(*(attempt() for _ in range(60)))

    assert sum(client.portal.call(run)) == 10


def test_parallel_guesses_cannot_exceed_the_otp_attempts(client, api, sql, monkeypatch):
    from app.core import phone_verification
    from app.core.database import AsyncSessionLocal
    api("POST", "/auth/send-otp", json={"phone": NEW_PHONE})
    compared = []
    monkeypatch.setattr(phone_verification, "hashes_match", lambda a, b: compared.append(1) or False)

    async def guess():
        async with AsyncSessionLocal() as db:
            return await phone_verification.check_code(db, NEW_PHONE, "000000")

    async def run():
        await asyncio.gather(*(guess() for _ in range(25)))

    client.portal.call(run)
    assert len(compared) == 5


@pytest.mark.parametrize("host,expected", [
    ("203.0.113.7", "203.0.113.7"),
    ("::ffff:203.0.113.7", "203.0.113.7"),
    ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
    ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
    ("testclient", "testclient"),
])
def test_client_address(host, expected):
    from types import SimpleNamespace
    from app.core.rate_limit import client_ip
    assert client_ip(SimpleNamespace(client=SimpleNamespace(host=host))) == expected


# --- Admin and health ------------------------------------------------------------------------------


def test_google_health_is_admin_only_and_real(api, make_user, sql):
    token = make_user()
    assert api("GET", "/admin/google-health", token).status_code == 403
    sql("UPDATE users SET role = 'ADMIN'")
    assert api("GET", "/admin/google-health", token).json() == []
    sql("""INSERT INTO google_connections (created_at, updated_at, business_id, google_subject, google_email,
           refresh_token_encrypted, access_token_encrypted, access_token_expires_at, scopes, status, connected_at)
           SELECT now(), now(), id, 's', 'o@x.test', 'TOKENVALUE', 'TOKENVALUE', now(), '', 'needs_reconnect', now()
           FROM businesses""")
    response = api("GET", "/admin/google-health", token)
    assert [(r["status"], r["linked_locations"]) for r in response.json()] == [("needs_reconnect", 0)]
    assert "TOKENVALUE" not in response.text


def test_workers_starting_together_create_one_admin(client, sql, monkeypatch):
    from app.core.bootstrap import ensure_development_admin
    from app.core.config import settings
    from app.core.database import AsyncSessionLocal
    monkeypatch.setattr(settings, "ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "Admin-pass-1")

    async def start():
        async with AsyncSessionLocal() as db:
            await ensure_development_admin(db)

    async def run():
        await asyncio.gather(*(start() for _ in range(4)))

    client.portal.call(run)
    assert len(sql("SELECT 1 FROM users WHERE email = 'admin@example.com'")) == 1

"""Chunk 2.7: audit log, browser sessions, security headers, key rotation and sender addresses.

Google and SMTP are simulated, every key is made up, and the database is temporary.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.fernet import Fernet
from sqlalchemy.exc import DBAPIError

from tests.conftest import BACKEND, COOKIE, PASSWORD, session_of
from tests.test_google import age_tokens, connect, google, start, status_of, user  # noqa: F401

SITE = "http://frontend.test"
OURS = {"X-Requested-With": "TickReply"}
SERVER = {"ENVIRONMENT": "production", "FRONTEND_URL": "https://www.tickreply-app.com", "SMTP_USER": "", "SMTP_PASSWORD": "",
          "GOOGLE_REVIEW_SYNC_ENABLED": "false", "CORS_ORIGINS": '["https://www.tickreply-app.com"]'}


@pytest.fixture
def setting(monkeypatch):
    from app.core.config import settings
    return lambda **values: [monkeypatch.setattr(settings, name, value) for name, value in values.items()]


# --- Audit log ------------------------------------------------------------------------------------


@pytest.fixture
def audit(sql):
    """The entries written since the test began; entries of earlier tests cannot be deleted."""
    before = sql("SELECT coalesce(max(id), 0) m FROM admin_audit_events")[0]["m"]
    return lambda action="%": [tuple(r.values()) for r in sql(
        "SELECT actor_id, action, target_type, target_id, outcome FROM admin_audit_events "
        "WHERE id > :b AND action LIKE :a ORDER BY id", b=before, a=action)]


@pytest.fixture
def admin(make_user, sql):
    token = make_user("admin@example.com")
    sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")
    return token  # user 1


def login(api, email="owner@example.com", password=PASSWORD, **kwargs):
    return api("POST", "/auth/login", json={"email": email, "password": password, **kwargs})


def test_changes_are_recorded_with_actor_target_and_outcome(api, admin, make_user, audit, sql):
    make_user()  # user 2
    began = datetime.now(timezone.utc) - timedelta(seconds=5)
    assert api("PUT", "/admin/users/2/status?active=false", admin).status_code == 200
    assert api("PUT", "/admin/users/2/status?active=false", admin).status_code == 200
    assert api("PUT", "/admin/users/2/status", admin).status_code == 200
    assert api("PUT", "/admin/users/999/status?active=false", admin).status_code == 404
    assert api("PUT", "/admin/users/1/status?active=false", admin).status_code == 400
    assert audit("user.%") == [
        (1, "user.suspend", "user", "2", "success"), (1, "user.suspend", "user", "2", "unchanged"),
        (1, "user.reactivate", "user", "2", "success"), (1, "user.suspend", "user", "999", "refused"),
        (1, "user.suspend", "user", "1", "refused"),
    ]
    newest = sql("SELECT max(occurred_at) t FROM admin_audit_events")[0]["t"]
    assert began < newest <= datetime.now(timezone.utc) + timedelta(seconds=5)


def test_plans_and_coupons_are_recorded(api, admin, audit, sql):
    sql("DELETE FROM coupons WHERE code = 'AUDIT1'")
    sql("DELETE FROM plans WHERE slug = 'audit-plan'")
    coupon = api("POST", "/admin/coupons", admin, json={"code": "AUDIT1", "discount_text": "x", "discount_percent": 5})
    assert coupon.status_code == 200
    assert api("DELETE", f"/admin/coupons/{coupon.json()['id']}", admin).status_code == 200
    assert api("DELETE", f"/admin/coupons/{coupon.json()['id']}", admin).status_code == 404
    plan = {"name": "A", "slug": "audit-plan", "price_inr": 1, "price_usd": 1}
    assert api("POST", "/admin/plans", admin, json=plan).status_code == 200
    assert api("POST", "/admin/plans", admin, json=plan).status_code == 409
    # Another database rule is broken: nothing is changed, and that is recorded.
    sql("ALTER TABLE plans ADD CONSTRAINT ck_test_only CHECK (slug <> 'audit-broken')")
    try:
        assert api("POST", "/admin/plans", admin, json={**plan, "slug": "audit-broken"}).status_code == 500
    finally:
        sql("ALTER TABLE plans DROP CONSTRAINT ck_test_only")
    assert [(a, t, o) for _, a, _, t, o in audit()] == [
        ("coupon.create", "AUDIT1", "success"), ("coupon.delete", "AUDIT1", "success"),
        ("coupon.delete", coupon.json()["id"], "refused"),
        ("plan.create", "audit-plan", "success"), ("plan.create", "audit-plan", "refused"),
        ("plan.create", "audit-broken", "failed"),
    ]
    sql("DELETE FROM plans WHERE slug = 'audit-plan'")


def test_no_change_without_its_entry(client, admin, make_user, monkeypatch, sql, audit):
    """If the entry cannot be written, the change must not happen either."""
    from app.core import audit as module
    make_user()
    real, broken = module.Entry.row, []

    def row(self, outcome=None):
        result = real(self, outcome)
        if not broken:
            broken.append(result)
            result.outcome = "not allowed by the database"
        return result
    monkeypatch.setattr(module.Entry, "row", row)
    answer = client.put("/api/v1/admin/users/2/status?active=false", headers={"Authorization": f"Bearer {admin}"})
    assert answer.status_code == 500
    assert sql("SELECT is_active FROM users WHERE id = 2")[0]["is_active"] is True
    assert audit("user.%") == [(1, "user.suspend", "user", "2", "failed")]


def test_parallel_changes_leave_one_entry_each(api, admin, make_user, audit, sql):
    make_user()
    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(lambda _: api("PUT", "/admin/users/2/status?active=false", admin).status_code, range(12)))
    assert codes == [200] * 12
    assert sorted(e[4] for e in audit("user.suspend")) == ["success"] + ["unchanged"] * 11
    ids = [r["id"] for r in sql("SELECT id FROM admin_audit_events ORDER BY id DESC LIMIT 12")]
    assert len(set(ids)) == 12


def test_opening_customer_data_is_recorded(api, admin, audit):
    for path in ("overview", "users", "businesses", "payments", "support-tickets", "google-health"):
        assert api("GET", f"/admin/{path}", admin).status_code == 200
    assert api("GET", "/admin/coupons", admin).status_code == 200  # no customer data
    assert audit() == [(1, "customer_data.view", "list", p, "success") for p in
                       ("overview", "users", "businesses", "payments", "support-tickets", "google-health")]


def test_admin_logins_are_recorded_and_others_are_not(api, admin, make_user, audit, sql):
    make_user()
    assert login(api).status_code == 200
    assert login(api, password="Wrong-secret-1").status_code == 401
    assert login(api, "nobody@example.com").status_code == 401
    assert audit() == []
    wrong = login(api, "admin@example.com", "Wrong-secret-1")
    assert (wrong.status_code, wrong.json()) == (401, login(api, "nobody@example.com").json())
    assert login(api, "admin@example.com").status_code == 200
    sql("UPDATE users SET is_active = false WHERE id = 1")
    assert login(api, "admin@example.com").status_code == 403
    assert audit() == [(None, "admin.login", "user", "1", "refused"), (1, "admin.login", "user", "1", "success"),
                       (1, "admin.login", "user", "1", "refused")]


def test_changed_admin_passwords_are_recorded(api, admin, emails, audit):
    body = {"current_password": PASSWORD, "new_password": "Changed-pass-2"}
    assert api("PUT", "/auth/change-password", admin, json=body).status_code == 200
    api("POST", "/auth/forgot-password", json={"email": "admin@example.com"})
    body = {"token": emails[-1]["token"], "new_password": "Changed-pass-3"}
    assert api("POST", "/auth/reset-password", json=body).status_code == 200
    assert [(a, e, o) for a, e, _, _, o in audit()] == [(1, "admin.password_change", "success"), (None, "admin.password_reset", "success")]


def test_ordinary_users_can_neither_read_nor_change_the_log(api, make_user, audit, client):
    token = make_user()
    assert api("GET", "/admin/audit-log", token).status_code == 403
    assert api("GET", "/admin/audit-log").status_code == 401
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        for path in ("/admin/audit-log", "/admin/audit-log/1"):
            assert api(method, path, token).status_code in (404, 405)
    assert audit() == [(1, "admin.access", "endpoint", "GET /admin/audit-log", "refused")]


def test_nobody_can_fill_the_log(api, make_user, audit):
    token = make_user()
    assert {api("GET", "/admin/users", token).status_code for _ in range(25)} == {403}
    assert len(audit("admin.access")) == 20


@pytest.mark.parametrize("statement", [
    "UPDATE admin_audit_events SET outcome = 'success'", "DELETE FROM admin_audit_events", "TRUNCATE admin_audit_events",
])
def test_the_database_refuses_to_change_entries(api, admin, sql, statement):
    api("GET", "/admin/users", admin)
    count = sql("SELECT count(*) c FROM admin_audit_events")
    with pytest.raises(DBAPIError, match="append-only"):
        sql(statement)
    assert sql("SELECT count(*) c FROM admin_audit_events") == count and count[0]["c"] > 0


def test_the_log_can_be_read_in_pages(api, admin, make_user, audit):
    make_user()
    for active in ("false", "true", "false"):
        api("PUT", f"/admin/users/2/status?active={active}", admin)
    first = api("GET", "/admin/audit-log?limit=2", admin).json()
    assert [e["action"] for e in first] == ["user.suspend", "user.reactivate"]
    assert (first[0]["actor_email"], first[0]["target_id"]) == ("admin@example.com", "2")
    older = api("GET", f"/admin/audit-log?limit=1&before={first[-1]['id']}", admin).json()
    assert [e["action"] for e in older] == ["user.suspend"]
    assert api("GET", "/admin/audit-log?limit=201", admin).status_code == 422


def test_the_log_holds_no_secrets_and_no_free_text(api, admin, make_user, sql):
    token = make_user()
    login(api, "admin@example.com", "Wrong-secret-1")
    api("GET", "/admin/users", admin)
    api("PUT", "/admin/users/2/status?active=false", admin)
    text = str([dict(r) for r in sql("SELECT * FROM admin_audit_events")])
    for private in ("Wrong-secret-1", PASSWORD, admin, token, "owner@example.com", "Test User", "Test Business"):
        assert private not in text
    columns = {r["c"] for r in sql("SELECT column_name c FROM information_schema.columns WHERE table_name = 'admin_audit_events'")}
    assert columns == {"id", "occurred_at", "actor_id", "action", "target_type", "target_id", "outcome"}


# --- Browser sessions -----------------------------------------------------------------------------


def browser(client, method, path, session, headers=OURS, **kwargs):
    return client.request(method, f"/api/v1{path}", headers={"Cookie": f"{COOKIE}={session}", **headers}, **kwargs)


def test_login_sets_a_cookie_that_scripts_cannot_read(api, make_user):
    token = make_user()
    answer = login(api)
    cookie = answer.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/" in cookie and "Max-Age=86400" in cookie
    assert "Domain" not in cookie and "Secure" not in cookie  # plain http during development
    assert set(answer.json()) == {"user"} and session_of(answer) not in answer.text and token not in answer.text


def test_servers_use_a_secure_cookie_bound_to_the_host(api, make_user, setting, client):
    make_user()
    setting(ENVIRONMENT="production")
    answer = login(api)
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("__Host-tickreply_session=") and "Secure" in cookie and "HttpOnly" in cookie
    assert "Path=/" in cookie and "Domain" not in cookie
    session = answer.cookies["__Host-tickreply_session"]
    # The name used in development, which other subdomains could set, is not accepted there.
    assert browser(client, "GET", "/auth/me", session).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Cookie": f"__Host-{COOKIE}={session}"}).status_code == 200


def test_not_remembered_sessions_end_with_the_browser(api, make_user):
    make_user()
    answer = login(api, remember_me=False)
    assert "Max-Age" not in answer.headers["set-cookie"] and "expires" not in answer.headers["set-cookie"].lower()
    change = api("PUT", "/auth/change-password", session_of(answer), json={"current_password": PASSWORD, "new_password": "Changed-pass-2"})
    assert change.status_code == 200 and "Max-Age" not in change.headers["set-cookie"]


def test_the_cookie_works_after_a_page_reload(api, make_user, client):
    make_user()
    session = session_of(login(api))
    for _ in range(3):
        assert browser(client, "GET", "/auth/me", session).json()["email"] == "owner@example.com"


def test_changes_need_our_header_and_our_website(make_user, client, sql):
    session = make_user()
    body = {"full_name": "Changed Name"}
    refused = [
        browser(client, "PUT", "/auth/profile", session, {}, json=body),
        browser(client, "PUT", "/auth/profile", session, {"X-Requested-With": "XMLHttpRequest"}, json=body),
    ]
    assert {(r.status_code, r.json()["code"]) for r in refused} == {(403, "CSRF_CHECK_FAILED")}
    for origin in ("https://evil.test", "null", "http://frontend.test.evil.test", "http://frontend.test:81", "https://frontend.test", "http://[broken"):
        answer = browser(client, "PUT", "/auth/profile", session, {**OURS, "Origin": origin}, json=body)
        assert (answer.status_code, answer.json()["code"]) == (403, "ORIGIN_NOT_ALLOWED"), origin
        assert "access-control-allow-origin" not in answer.headers and answer.headers["x-content-type-options"] == "nosniff"
    assert sql("SELECT full_name FROM users")[0]["full_name"] == "Test User"
    assert browser(client, "PUT", "/auth/profile", session, {**OURS, "Origin": SITE}, json=body).status_code == 200


def test_other_websites_cannot_log_a_visitor_in(api, make_user):
    make_user()
    answer = api("POST", "/auth/login", headers={"Origin": "https://evil.test"}, json={"email": "owner@example.com", "password": PASSWORD})
    assert answer.status_code == 403 and "set-cookie" not in answer.headers


def test_cors_lets_only_our_website_use_the_session(client):
    def preflight(origin):
        return client.options("/api/v1/auth/me", headers={
            "Origin": origin, "Access-Control-Request-Method": "PUT", "Access-Control-Request-Headers": "x-requested-with,content-type"})
    allowed = preflight(SITE)
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == SITE
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in preflight("https://evil.test").headers


def test_signing_out_ends_the_session_on_the_server(api, make_user, client, sql):
    make_user()
    session, other = session_of(login(api)), session_of(login(api))
    answer = browser(client, "POST", "/auth/logout", session)
    assert answer.status_code == 204 and "Max-Age=0" in answer.headers["set-cookie"] and "HttpOnly" in answer.headers["set-cookie"]
    assert browser(client, "GET", "/auth/me", session).status_code == 401
    assert api("GET", "/auth/me", session).status_code == 401  # nor as a copied token
    assert browser(client, "GET", "/auth/me", other).status_code == 200  # other devices stay signed in
    for again in (session, "forged", ""):
        assert browser(client, "POST", "/auth/logout", again).status_code == 204
    assert len(sql("SELECT 1 FROM revoked_sessions")) == 1 and session not in str(sql("SELECT * FROM revoked_sessions"))


def test_other_websites_cannot_sign_a_user_out(make_user, client):
    session = make_user()
    assert browser(client, "POST", "/auth/logout", session, {}).status_code == 403
    assert browser(client, "GET", "/auth/me", session).status_code == 200


def test_expired_entries_of_signed_out_sessions_are_removed(make_user, client, sql):
    sql("INSERT INTO revoked_sessions VALUES ('old', now() - interval '1 second')")
    browser(client, "POST", "/auth/logout", make_user())
    assert sql("SELECT 1 FROM revoked_sessions WHERE session_id = 'old'") == []


def signed(key=None, algorithm="HS256", **claims):
    from app.core.config import settings
    return jwt.encode(claims, settings.SECRET_KEY if key is None else key, algorithm=algorithm)


def test_expired_forged_and_incomplete_sessions_are_refused(api, make_user, client, sql):
    make_user()
    now = datetime.now(timezone.utc)
    good = {"sub": "1", "sid": sql("SELECT session_key k FROM users")[0]["k"], "jti": "a" * 32, "exp": now + timedelta(minutes=5)}
    assert browser(client, "GET", "/auth/me", signed(**good)).status_code == 200
    bad = [
        signed(**{**good, "exp": now - timedelta(seconds=1)}), signed(key="x" * 40, **good), signed(key="", algorithm="none", **good),
        signed(algorithm="HS512", **good), "not.a.token",
        *(signed(**{k: v for k, v in good.items() if k != missing}) for missing in good),
        signed(**{**good, "sub": "2"}), signed(**{**good, "sid": "other"}),
    ]
    for token in bad:
        assert browser(client, "GET", "/auth/me", token).status_code == 401, token
        assert api("GET", "/auth/me", token).status_code == 401, token


def test_the_token_lasts_as_long_as_configured(api, make_user, setting, client, sql):
    make_user()
    setting(ACCESS_TOKEN_EXPIRE_MINUTES=5)
    claims = jwt.decode(session_of(login(api)), options={"verify_signature": False})
    remaining = claims["exp"] - datetime.now(timezone.utc).timestamp()
    assert 280 < remaining <= 301


def test_closing_the_account_removes_the_cookie(make_user, client):
    session = make_user()
    answer = browser(client, "DELETE", "/auth/account", session)
    assert answer.status_code == 200 and "Max-Age=0" in answer.headers["set-cookie"]
    assert browser(client, "GET", "/auth/me", session).status_code == 401


# --- Headers --------------------------------------------------------------------------------------


def test_every_kind_of_answer_has_the_headers(client, make_user, api, monkeypatch):
    token = make_user()
    answers = [
        client.get("/"), client.get("/api/v1/auth/signup-status"), client.get("/nothing-here"), api("GET", "/auth/me"),
        api("POST", "/auth/login", json={}), api("GET", "/reviews", token),
        client.options("/api/v1/auth/me", headers={"Origin": SITE, "Access-Control-Request-Method": "GET"}),
    ]
    assert [a.status_code for a in answers] == [200, 200, 404, 401, 422, 200, 200]
    for answer in answers:
        headers = answer.headers
        assert "default-src 'none'" in headers["content-security-policy"] and "frame-ancestors 'none'" in headers["content-security-policy"]
        assert (headers["x-content-type-options"], headers["x-frame-options"]) == ("nosniff", "DENY")
        assert headers["referrer-policy"] == "no-referrer" and "camera=()" in headers["permissions-policy"]
        assert headers["cache-control"] == "no-store" and "strict-transport-security" not in headers


def test_unexpected_errors_have_the_headers_and_no_details(monkeypatch, client):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.routers import auth
    monkeypatch.setattr(auth, "decode_claims", lambda token: 1 / 0)
    calls = TestClient(app, raise_server_exceptions=False)  # without "with": the lifespan already runs
    answer = calls.get("/api/v1/auth/me", headers={"Authorization": "Bearer x"})
    assert answer.status_code == 500 and answer.json()["code"] == "INTERNAL_ERROR" and "division" not in answer.text
    assert answer.headers["x-content-type-options"] == "nosniff"


def test_hsts_only_over_https_and_only_on_servers(client, setting):
    def hsts(url):
        return client.get(url).headers.get("strict-transport-security")
    assert hsts("https://testserver/") is None
    setting(ENVIRONMENT="production")
    assert hsts("http://testserver/") is None
    assert hsts("https://testserver/") == "max-age=31536000"


def test_the_receipt_page_is_styled_but_runs_nothing(api, make_user, sql):
    token = make_user()
    sql("""INSERT INTO billing_invoices (created_at, updated_at, invoice_number, user_id, plan_name, plan_slug, billing_cycle, currency,
           amount, discount_amount, status, payment_method) VALUES (now(), now(), 'T-1', 1, 'G', 'growth', 'monthly', 'INR', 1, 0, 'Paid', 'x')""")
    policy = api("GET", f"/billing/invoices/{sql('SELECT max(id) i FROM billing_invoices')[0]['i']}/pdf", token).headers["content-security-policy"]
    assert "style-src 'unsafe-inline'" in policy and "script-src" not in policy and "sandbox" in policy and "default-src 'none'" in policy


# --- Encryption key rotation ------------------------------------------------------------------------


def new_key():
    return Fernet.generate_key().decode()


@pytest.fixture
def rotate(client):
    from app.core.database import AsyncSessionLocal
    from app.rotate_google_key import rotate as run

    def call(apply=True):
        async def go():
            async with AsyncSessionLocal() as db:
                return dict(await run(db, apply))
        return client.portal.call(go)
    return call


def tokens(sql):
    return dict(sql("SELECT refresh_token_encrypted r, access_token_encrypted a FROM google_connections")[0])


def test_values_name_their_key_and_old_values_stay_readable(setting):
    from app.core import token_crypto as crypto
    old, new = new_key(), new_key()
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=old)
    first = crypto.encrypt("secret")
    bare = Fernet(old.encode()).encrypt(b"secret").decode()  # as written before Chunk 2.7
    assert first.startswith(f"v1:{crypto.key_id(old)}:") and "secret" not in first and old not in first
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=f"{new},{old}")
    assert crypto.decrypt(first) == crypto.decrypt(bare) == "secret"
    assert not crypto.uses_current_key(first) and not crypto.uses_current_key(bare)
    assert crypto.uses_current_key(crypto.encrypt("secret"))
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=new)
    for value in (first, bare, "v1:", "v1:unknown", f"v1:{crypto.key_id(new)}:{bare}", "", "rubbish"):
        with pytest.raises(crypto.TokenDecryptionError):
            crypto.decrypt(value)


def test_a_whole_rotation_keeps_the_connection(api, connect, user, google, sql, setting, rotate):  # noqa: F811
    from app.core.config import settings
    from app.core.token_crypto import decrypt
    old, new = settings.GOOGLE_TOKEN_ENCRYPTION_KEY, new_key()
    connect(user)
    # One token as Chunk 2.6 stored it.
    sql("UPDATE google_connections SET refresh_token_encrypted = :t", t=Fernet(old.encode()).encrypt(b"refresh-secret-1").decode())
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=f"{old},{new}")
    age_tokens(sql)
    assert status_of(api, user)["status"] == "connected"
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=f"{new},{old}")
    before = tokens(sql)
    assert rotate(apply=False) == {"outdated": 2} and tokens(sql) == before
    assert rotate() == {"rotated": 2} and rotate() == {"current": 2}
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=new)
    assert decrypt(tokens(sql)["r"]) == "refresh-secret-1"
    age_tokens(sql)
    assert status_of(api, user)["status"] == "connected"


def test_unreadable_tokens_are_reported_and_left_alone(connect, user, google, sql, setting, rotate):  # noqa: F811
    connect(user)
    before = tokens(sql)
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=new_key())
    assert rotate() == {"unreadable": 2} and tokens(sql) == before


def test_a_started_connection_survives_the_rotation(api, start, user, google, sql, setting, rotate):  # noqa: F811
    from app.core.config import settings
    state = start(user)
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=f"{new_key()},{settings.GOOGLE_TOKEN_ENCRYPTION_KEY}")
    assert rotate() == {"rotated": 1}
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=settings.GOOGLE_TOKEN_ENCRYPTION_KEY.split(",")[0])
    state = state["state"] if isinstance(state, dict) else state
    answer = api("POST", "/google/oauth/complete", user, json={"code": "good-code", "state": state})
    assert answer.status_code == 200, answer.text


def test_a_token_renewed_during_the_rotation_is_kept(client, connect, user, google, sql, setting, rotate, monkeypatch):  # noqa: F811
    """Google returns a new refresh token at the moment the stored one is encrypted again."""
    from app.core import google_client, google_connection
    from app.core.config import settings
    from app.core.database import AsyncSessionLocal, engine
    from app.core.token_crypto import decrypt, uses_current_key
    from app.rotate_google_key import rotate as run
    connect(user)
    setting(GOOGLE_TOKEN_ENCRYPTION_KEY=f"{new_key()},{settings.GOOGLE_TOKEN_ENCRYPTION_KEY}")

    async def answer(refresh_token):
        async with AsyncSessionLocal() as db:
            await run(db, True)
        return {"access_token": "renewed", "expires_in": 3599, "refresh_token": "refresh-secret-new"}
    monkeypatch.setattr(google_client, "refresh_access_token", answer)

    async def refresh():
        async with AsyncSessionLocal() as db:
            await google_connection.refresh(db, await google_connection.get_connection(db, 1))
    client.portal.call(refresh)
    stored = tokens(sql)
    assert (decrypt(stored["r"]), decrypt(stored["a"])) == ("refresh-secret-new", "renewed")
    assert uses_current_key(stored["r"])


def test_the_command_counts_without_changing_and_prints_no_secret(client, connect, user, google, sql):  # noqa: F811
    from app.core.config import settings
    connect(user)
    before, new = tokens(sql), new_key()
    env = {**os.environ, "GOOGLE_TOKEN_ENCRYPTION_KEY": f"{new},{settings.GOOGLE_TOKEN_ENCRYPTION_KEY}"}

    def command(*args):
        return subprocess.run([sys.executable, "-m", "app.rotate_google_key", *args], cwd=BACKEND, env=env, capture_output=True, text=True)
    check = command()
    assert check.returncode == 1 and "outdated: 2" in check.stdout and tokens(sql) == before, check.stderr
    done = command("--apply")
    assert done.returncode == 0 and "rotated: 2" in done.stdout and "no longer needed" in done.stdout, done.stderr
    assert command().returncode == 0
    for secret in (new, "refresh-secret", "access-secret", "gAAAA"):
        assert secret not in check.stdout + check.stderr + done.stdout + done.stderr


# --- Configuration ------------------------------------------------------------------------------------


def load(code="print('started')", **env):
    code = "from app.core.config import settings as s\n" + code
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env={**os.environ, **env}, capture_output=True, text=True)


MAIL = {"SMTP_USER": "mail-user", "SMTP_PASSWORD": "leak-me"}


@pytest.mark.parametrize("override,name", [
    ({**MAIL, "EMAILS_FROM_EMAIL": ""}, "EMAILS_FROM_EMAIL"),
    ({**MAIL, "EMAILS_FROM_EMAIL": "", "EMAILS_FROM_VERIFIED": "true"}, "EMAILS_FROM_EMAIL"),
    ({**MAIL, "EMAILS_FROM_EMAIL": "sender@tickreply-app.com"}, "EMAILS_FROM_VERIFIED"),
    ({"EMAILS_FROM_EMAIL": "not an address"}, "EMAILS_FROM_EMAIL"),
    ({"EMAILS_FROM_EMAIL": "a@b.com\nBcc: x@leak-me.com"}, "EMAILS_FROM_EMAIL"),
    ({"CORS_ORIGINS": '["http://localhost:5173"]'}, "CORS_ORIGINS"),
    ({"ALGORITHM": "none"}, "ALGORITHM"),
])
def test_unsafe_production_settings_stop_the_start(override, name):
    result = load(**{**SERVER, **override})
    assert result.returncode != 0 and name in result.stderr and "leak-me" not in result.stderr


def test_production_email_needs_a_verified_configured_sender():
    code = "from app.core.email import is_email_configured as c\nprint(c(), s.email_sender)"
    ready = {**MAIL, "EMAILS_FROM_EMAIL": "sender@tickreply-app.com", "EMAILS_FROM_VERIFIED": "true"}
    assert load(code, **{**SERVER, **ready}).stdout.split() == ["True", "sender@tickreply-app.com"]
    off = load(code + "\nprint([x for x in s.unconfigured_integrations() if 'email' in x])", **{**SERVER, "EMAILS_FROM_EMAIL": ""})
    assert off.stdout.startswith("False None") and "EMAILS_FROM_EMAIL" in off.stdout, off.stderr


def test_only_development_may_send_from_the_smtp_account(setting):
    from app.core.config import settings
    setting(SMTP_USER="me@example.com", EMAILS_FROM_EMAIL=None)
    assert settings.email_sender == "me@example.com"
    setting(ENVIRONMENT="production")
    assert settings.email_sender is None


def test_no_address_of_an_unverified_domain_is_built_in():
    from app.core.config import Settings
    assert not Settings.model_fields["ADMIN_EMAIL"].default and Settings.model_fields["EMAILS_FROM_EMAIL"].default is None
    project = BACKEND.parent
    files = [p for root in (BACKEND / "app", project / "src") for p in root.rglob("*") if p.suffix in (".py", ".ts", ".tsx")]
    for path in (*files, BACKEND / ".env.example", project / "README.md"):
        assert "@revora.ai" not in path.read_text(encoding="utf-8"), path


def test_a_server_allows_only_its_own_website_by_default():
    code = """
import os
os.environ.pop("CORS_ORIGINS", None)
from app.core import config
config.Settings.model_config["env_file"] = None
print(config.Settings().allowed_origins)
"""
    assert load(code, **SERVER).stdout.strip() == "['https://www.tickreply-app.com']"

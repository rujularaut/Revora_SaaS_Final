"""Integration tests against PostgreSQL, in a temporary database built by Alembic.

Every credential is overridden before the app is imported, so a developer's .env is never
used and no test can reach a real Google, Twilio or SMTP account.
"""
import asyncio
import os
import re
import subprocess
import sys
import uuid
from http.cookiejar import DefaultCookiePolicy
from pathlib import Path

import asyncpg
import httpx
import pytest
from cryptography.fernet import Fernet

BACKEND = Path(__file__).resolve().parents[1]
SERVER = os.environ.get("TEST_DATABASE_SERVER", "revora:revorapass@localhost:5433")
DB_NAME = f"tickreply_test_{uuid.uuid4().hex[:10]}"

os.environ.update({
    "ENVIRONMENT": "test",
    "DEV_OTP_BYPASS": "false",
    "DATABASE_URL": f"postgresql+asyncpg://{SERVER}/{DB_NAME}",
    "SECRET_KEY": "test-only-" + uuid.uuid4().hex,
    "ADMIN_EMAIL": "", "ADMIN_PASSWORD": "",
    "CORS_ORIGINS": '["http://localhost:5173"]',
    "EMAILS_FROM_EMAIL": "sender@example.com", "EMAILS_FROM_VERIFIED": "false",
    "FRONTEND_URL": "http://frontend.test",
    "SMTP_USER": "smtp-user", "SMTP_PASSWORD": "smtp-password", "GEMINI_API_KEY": "", "OPENAI_API_KEY": "",
    "RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "", "RAZORPAY_WEBHOOK_SECRET": "",
    # On only here, against a simulated Twilio.
    "WHATSAPP_NOTIFICATIONS_ENABLED": "true", "TWILIO_STATUS_CALLBACK_URL": "",
    "TWILIO_ACCOUNT_SID": "AC-test-account", "TWILIO_AUTH_TOKEN": "test-auth-token",
    "TWILIO_WHATSAPP_NUMBER": "+15550000000", "TWILIO_MESSAGING_SERVICE_SID": "",
    "TWILIO_CONTENT_SID": "HX-review-alert", "TWILIO_OTP_CONTENT_SID": "",
    "GOOGLE_CLIENT_ID": "test-client-id", "GOOGLE_CLIENT_SECRET": "test-client-secret",
    "GOOGLE_TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "GOOGLE_REDIRECT_URI": "", "GOOGLE_OAUTH_TESTING_MODE": "true",
    "GOOGLE_REVIEW_AGGREGATION_ALLOWED": "false", "GOOGLE_REVIEW_AI_ALLOWED": "false",
    "GOOGLE_REVIEW_AI_PILOT_ENABLED": "false",
    # On only here, against a simulated Google.
    "GOOGLE_REVIEW_SYNC_ENABLED": "true", "PRICES_CONFIRMED": "false",
    "TWILIO_WEBHOOK_VALIDATE": "true", "TWILIO_WEBHOOK_URL": "", "TERMS_URL": "", "PRIVACY_URL": "",
})


async def _admin_sql(sql: str) -> None:
    connection = await asyncpg.connect(f"postgresql://{SERVER}/postgres")
    try:
        await connection.execute(sql)
    finally:
        await connection.close()


#: The started test client, while there is one.
_running = []


def alembic(*args: str) -> None:
    """Migrate the test database. Alembic runs in a process of its own, so the app does not notice:
    its open connections would keep prepared statements with the columns of the old schema, and
    PostgreSQL refuses those. Therefore the app gets new connections, as after a real deployment."""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=BACKEND, capture_output=True, text=True
    )
    for test_client in _running:
        from app.core.database import engine
        test_client.portal.call(engine.dispose)
    assert result.returncode == 0, result.stderr[-2000:]


@pytest.fixture(scope="session")
def client():
    asyncio.run(_admin_sql(f'CREATE DATABASE "{DB_NAME}"'))
    try:
        alembic("upgrade", "head")
        from fastapi.testclient import TestClient
        from app.main import app

        with TestClient(app) as test_client:
            # Not a browser: every request says itself whose session it uses.
            test_client.cookies.jar.set_policy(DefaultCookiePolicy(allowed_domains=[]))
            _running.append(test_client)
            try:
                yield test_client
            finally:
                _running.clear()
    finally:
        asyncio.run(_admin_sql(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)'))


@pytest.fixture
def sql(client):
    """Run SQL on the app's own event loop; returns rows for SELECT."""
    from sqlalchemy import text
    from app.core.database import engine

    async def run(statement, params):
        async with engine.begin() as connection:
            result = await connection.execute(text(statement), params)
            return result.mappings().all() if result.returns_rows else result.rowcount

    return lambda statement, **params: client.portal.call(run, statement, params)


@pytest.fixture(autouse=True)
def clean(sql):
    """An empty database with the three plans. The trial has room for many locations, because
    most tests are not about limits; tests/test_billing.py sets the real ones."""
    sql("TRUNCATE users, phone_verifications, rate_limit_counters, webhook_messages, plans, coupons, trial_claims, "
        "payment_events RESTART IDENTITY CASCADE")
    sql("INSERT INTO plans (id, name, slug, price_inr, price_usd, locations_limit, reviews_limit, features, is_active) VALUES "
        "('1', 'Starter', 'starter', 1999, 29, 100, 100000, '[]', false), "
        "('2', 'Growth', 'growth', 4999, 69, 5, 2500, '[]', true), "
        "('3', 'Pro', 'scale', 9999, 139, 20, 10000, '[]', true)")


class FakeTwilio:
    def __init__(self):
        self.messages, self.fail = [], False

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.fail:
            return httpx.Response(401, json={"code": 20003, "message": "Authenticate"})
        self.messages.append(dict(httpx.QueryParams(request.content.decode())))
        return httpx.Response(201, json={"sid": "SM1", "status": "queued"})

    @property
    def last_code(self) -> str:
        return re.search(r"\b\d{6}\b", self.messages[-1]["Body"]).group()


@pytest.fixture(autouse=True)
def twilio(client, monkeypatch):
    from app.core import whatsapp

    fake = FakeTwilio()
    monkeypatch.setattr(
        whatsapp, "_build_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    )
    return fake


class FakeGemini:
    """Writes the replies. The sentiment is not simulated, so it comes from the stars."""

    def __init__(self):
        self.prompts, self.fail, self.text = [], False, "AI draft {}"

    async def generate(self, prompt, output_type, system):
        from app.core import gemini_client
        if output_type is not gemini_client._ReplyOutput:
            raise gemini_client.GeminiNotConfiguredError("not simulated")
        self.prompts.append(f"{system}\n{prompt}")
        if self.fail:
            raise gemini_client.GeminiError("simulated failure")
        return output_type(reply=self.text.format(len(self.prompts))), {}


@pytest.fixture(autouse=True)
def gemini(client, monkeypatch):
    from app.core import gemini_client

    fake = FakeGemini()
    fake.original = gemini_client._generate_structured
    monkeypatch.setattr(gemini_client, "_generate_structured", fake.generate)
    return fake


@pytest.fixture
def opt_in(sql):
    """Every customer so far turns WhatsApp alerts on."""
    return lambda: sql("UPDATE whatsapp_settings SET opted_in_phone = phone_number, opted_in_at = now()")


@pytest.fixture(autouse=True)
def emails(client, monkeypatch):
    from app.routers import auth

    sent = []
    monkeypatch.setattr(auth, "send_password_reset_email", lambda **kwargs: sent.append(kwargs))
    return sent


@pytest.fixture
def api(client):
    """call(method, path, token=None, **kwargs) below /api/v1."""
    def call(method, path, token=None, **kwargs):
        headers = {**kwargs.pop("headers", {}), **({"Authorization": f"Bearer {token}"} if token else {})}
        return client.request(method, f"/api/v1{path}", headers=headers, **kwargs)
    return call


PASSWORD = "Original-pass-1"
COOKIE = "tickreply_session"


def session_of(response) -> str:
    """The session that this response gave to the browser."""
    return response.cookies[COOKIE]


@pytest.fixture
def verify_phone(api, twilio):
    def run(phone):
        assert api("POST", "/auth/send-otp", json={"phone": phone}).status_code == 200
        response = api("POST", "/auth/verify-otp", json={"phone": phone, "otp": twilio.last_code})
        assert response.status_code == 200
        return response.json()["phone_verification_token"]
    return run


def signup_body(email, phone, proof):
    return {
        "full_name": "Test User", "email": email, "password": PASSWORD, "phone": phone,
        "phone_verification_token": proof, "business_name": "Test Business",
    }


@pytest.fixture
def make_user(api, verify_phone):
    """Create a user through the real signup flow; returns the session token."""
    count = iter(range(100, 999))

    def run(email="owner@example.com"):
        phone = f"+919876543{next(count)}"
        response = api("POST", "/auth/signup", json=signup_body(email, phone, verify_phone(phone)))
        assert response.status_code == 201, response.text
        return session_of(response)
    return run

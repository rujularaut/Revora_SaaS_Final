"""TEMPORARY: delete together with app/core/dev_otp_bypass.py."""
import os
import subprocess
import sys

import httpx
import pytest

from tests.conftest import BACKEND, PASSWORD, session_of, signup_body

PHONE = "+919876500001"


def body(**changes):
    result = {**signup_body("dev@example.com", PHONE, None), **changes}
    if result["phone_verification_token"] is None:
        del result["phone_verification_token"]
    return result


@pytest.fixture
def local(client):
    """Request as a browser on this computer would make it, unless told otherwise."""
    from app.main import app

    def call(path="/auth/dev-signup", peer="127.0.0.1", host="localhost:8000", headers=None, json=None):
        async def run():
            transport = httpx.ASGITransport(app=app, client=(peer, 50000))
            async with httpx.AsyncClient(transport=transport, base_url=f"http://{host}") as http:
                return await http.post(f"/api/v1{path}", json=json or body(), headers=headers)
        return client.portal.call(run)
    return call


@pytest.fixture
def configure(monkeypatch):
    from app.core.config import settings

    def run(environment="development", flag=True):
        monkeypatch.setattr(settings, "ENVIRONMENT", environment)
        monkeypatch.setattr(settings, "DEV_OTP_BYPASS", flag)
    return run


# --- Enabled -------------------------------------------------------------------------


@pytest.mark.parametrize("peer,host", [
    ("127.0.0.1", "localhost:8000"), ("127.0.0.1", "127.0.0.1:8000"),
    ("::1", "[::1]:8000"), ("::ffff:127.0.0.1", "localhost:8000"),
])
def test_local_signup_creates_a_normal_account_and_session(local, configure, api, sql, twilio, peer, host):
    configure()
    response = local(peer=peer, host=host)
    assert response.status_code == 201, response.text
    assert api("GET", "/auth/me", session_of(response)).json()["email"] == "dev@example.com"
    user = sql("SELECT role::text, hashed_password FROM users")[0]
    assert user["role"] == "USER" and user["hashed_password"].startswith("$2")
    assert len(sql("SELECT 1 FROM businesses")) == len(sql("SELECT 1 FROM locations")) == 1
    assert twilio.messages == []
    assert api("POST", "/auth/login", json={"email": "dev@example.com", "password": PASSWORD}).status_code == 200


@pytest.mark.parametrize("changes,status", [
    ({"password": "short"}, 422), ({"password": "x" * 73}, 422), ({"email": "nope"}, 422),
    ({"business_name": " "}, 422), ({"phone": "+91 98xxx 12345"}, 400),
])
def test_other_validation_still_applies(local, configure, sql, changes, status):
    configure()
    assert local(json=body(**changes)).status_code == status
    assert sql("SELECT 1 FROM users") == []


def test_duplicate_email_is_refused(local, configure):
    configure()
    assert local().status_code == 201
    assert local().status_code == 400


def test_signup_rate_limit_is_shared_with_the_normal_endpoint(local, configure):
    configure()
    forged = body(phone_verification_token="f" * 43)
    assert [local("/auth/signup", json=forged).status_code for _ in range(10)] == [400] * 10
    assert [local(json=body(phone="+91 98xxx 12345")).status_code for _ in range(11)] == [400] * 10 + [429]


def test_everything_else_still_requires_a_real_code(local, configure, api, twilio):
    """No universal code, and the normal endpoints are not relaxed by the flag."""
    configure()
    assert local("/auth/signup").status_code == 422
    assert local("/auth/signup", json=body(phone_verification_token="f" * 43)).status_code == 400
    assert local("/auth/send-otp", json={"phone": PHONE}).status_code == 200
    real = twilio.last_code
    for guess in {"000000", "123456", "111111"} - {real}:
        assert local("/auth/verify-otp", json={"phone": PHONE, "otp": guess}).status_code == 400
    token = session_of(local())
    changed = api("PUT", "/auth/profile", token, json={"phone": "+14155550100"})
    assert (changed.status_code, changed.json()["code"]) == (400, "PHONE_NOT_VERIFIED")


# --- Refused -----------------------------------------------------------------------------


def assert_refused(response, sql):
    assert response.status_code == 404
    assert sql("SELECT 1 FROM users") == []


def test_refused_when_the_flag_is_off(local, configure, sql):
    configure(flag=False)
    assert_refused(local(), sql)


@pytest.mark.parametrize("environment", ["production", "staging", "test", "", "dev", "development-eu"])
def test_refused_outside_development_even_with_the_flag_on(local, configure, sql, environment):
    configure(environment)
    assert_refused(local(), sql)


@pytest.mark.parametrize("request_options", [
    {"peer": "192.168.1.20"},
    {"peer": "203.0.113.7"},
    {"peer": "203.0.113.7", "headers": {"X-Forwarded-For": "127.0.0.1"}},
    {"host": "192.168.1.5:8000"},
    {"host": "abc.ngrok-free.app"},
    {"host": "localhost.evil.test"},
    {"headers": {"X-Forwarded-For": "203.0.113.7"}},
    {"headers": {"X-Forwarded-For": "127.0.0.1"}},
    {"headers": {"Forwarded": "for=127.0.0.1"}},
    {"headers": {"X-Forwarded-Host": "localhost"}},
    {"headers": {"X-Real-IP": "127.0.0.1"}},
])
def test_refused_unless_the_request_is_really_local(local, configure, sql, request_options):
    configure()
    assert_refused(local(**request_options), sql)


def load_config(**env):
    """Import the settings in a new process; None removes a variable. Ignores backend/.env."""
    merged = {**os.environ, **env}
    merged = {k: v for k, v in merged.items() if v is not None}
    code = (
        "import pydantic_settings as p; o = p.SettingsConfigDict\n"
        "p.SettingsConfigDict = lambda **k: o(**{**k, 'env_file': None})\n"
        "from app.core.config import settings as s; print(s.DEV_OTP_BYPASS, s.is_explicit_development)"
    )
    return subprocess.run([sys.executable, "-c", code], cwd=BACKEND, env=merged, capture_output=True, text=True)


@pytest.mark.parametrize("environment", ["production", "staging", "test", None])
def test_backend_does_not_start_with_the_flag_outside_development(environment):
    """None: ENVIRONMENT is missing, so its default must not count as development."""
    result = load_config(
        ENVIRONMENT=environment, DEV_OTP_BYPASS="true", FRONTEND_URL="https://app.example.com"
    )
    assert result.returncode != 0
    # "staging" is refused as such, whatever the flag says.
    reason = "ENVIRONMENT must be" if environment == "staging" else "DEV_OTP_BYPASS is only allowed"
    assert reason in result.stderr


def test_flag_is_off_by_default_and_works_in_development(tmp_path):
    assert load_config(ENVIRONMENT="development", DEV_OTP_BYPASS=None).stdout.split() == ["False", "True"]
    assert load_config(ENVIRONMENT="development", DEV_OTP_BYPASS="true").stdout.split() == ["True", "True"]

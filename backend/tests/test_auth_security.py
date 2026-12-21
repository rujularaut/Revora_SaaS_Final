"""OTP, signup, password reset and rate limiting."""
import re

import pytest

from tests.conftest import PASSWORD, session_of, signup_body

PHONE = "+919876500001"


def login(api, email="owner@example.com", password=PASSWORD):
    return api("POST", "/auth/login", json={"email": email, "password": password})


def token_in(email):
    return re.search(r"token=(.+)$", email["reset_url"]).group(1)


# --- OTP ---------------------------------------------------------------------


def test_otp_is_sent_but_never_returned(api, twilio):
    response = api("POST", "/auth/send-otp", json={"phone": PHONE})
    assert response.status_code == 200
    assert twilio.last_code not in response.text
    assert "otp_demo" not in response.text


def test_otp_message_does_not_use_the_review_template(api, twilio):
    api("POST", "/auth/send-otp", json={"phone": PHONE})
    assert "ContentSid" not in twilio.messages[-1]


def test_otp_uses_its_own_template_when_configured(api, twilio, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "TWILIO_OTP_CONTENT_SID", "HX-otp")
    api("POST", "/auth/send-otp", json={"phone": PHONE})
    message = twilio.messages[-1]
    assert message["ContentSid"] == "HX-otp"
    assert re.fullmatch(r'\{"1": "\d{6}"\}', message["ContentVariables"])


def test_undelivered_otp_is_an_error_without_code_or_internals(api, twilio, sql):
    twilio.fail = True
    response = api("POST", "/auth/send-otp", json={"phone": PHONE})
    assert response.status_code == 503
    assert response.json()["code"] == "OTP_DELIVERY_FAILED"
    assert not re.search(r"\d{6}|TWILIO", response.text)
    assert sql("SELECT * FROM phone_verifications") == []


def test_missing_twilio_configuration_never_simulates_success(api, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "TWILIO_ACCOUNT_SID", "")
    assert api("POST", "/auth/send-otp", json={"phone": PHONE}).status_code == 503


def test_otp_is_stored_hashed(api, twilio, sql):
    api("POST", "/auth/send-otp", json={"phone": PHONE})
    stored = sql("SELECT code_hash FROM phone_verifications")[0]["code_hash"]
    assert len(stored) == 64 and stored != twilio.last_code


def test_correct_code_fails_after_too_many_wrong_attempts(api, twilio):
    api("POST", "/auth/send-otp", json={"phone": PHONE})
    wrong = "000000" if twilio.last_code != "000000" else "111111"
    for _ in range(5):
        assert api("POST", "/auth/verify-otp", json={"phone": PHONE, "otp": wrong}).status_code == 400
    response = api("POST", "/auth/verify-otp", json={"phone": PHONE, "otp": twilio.last_code})
    assert response.status_code == 400


def test_expired_code_fails(api, twilio, sql):
    api("POST", "/auth/send-otp", json={"phone": PHONE})
    sql("UPDATE phone_verifications SET expires_at = now() - interval '1 second'")
    response = api("POST", "/auth/verify-otp", json={"phone": PHONE, "otp": twilio.last_code})
    assert response.status_code == 400


def test_code_works_once(api, twilio, verify_phone):
    verify_phone(PHONE)
    response = api("POST", "/auth/verify-otp", json={"phone": PHONE, "otp": twilio.last_code})
    assert response.status_code == 400


# --- Signup ------------------------------------------------------------------


def test_signup_without_proof_is_rejected(api, sql):
    body = signup_body("a@example.com", PHONE, "x")
    del body["phone_verification_token"]
    assert api("POST", "/auth/signup", json=body).status_code == 422
    assert sql("SELECT * FROM users") == []


def test_signup_with_forged_proof_is_rejected(api, verify_phone, sql):
    verify_phone(PHONE)  # A verified phone alone must not be enough.
    response = api("POST", "/auth/signup", json=signup_body("a@example.com", PHONE, "f" * 43))
    assert (response.status_code, response.json()["code"]) == (400, "PHONE_NOT_VERIFIED")
    assert sql("SELECT * FROM users") == []


def test_proof_is_bound_to_the_phone(api, verify_phone):
    proof = verify_phone(PHONE)
    assert api("POST", "/auth/signup", json=signup_body("a@example.com", "+919876500002", proof)).status_code == 400


def test_proof_is_single_use(api, verify_phone):
    proof = verify_phone(PHONE)
    assert api("POST", "/auth/signup", json=signup_body("a@example.com", PHONE, proof)).status_code == 201
    assert api("POST", "/auth/signup", json=signup_body("b@example.com", PHONE, proof)).status_code == 400


def test_proof_expires(api, verify_phone, sql):
    proof = verify_phone(PHONE)
    sql("UPDATE phone_verifications SET expires_at = now() - interval '1 second'")
    assert api("POST", "/auth/signup", json=signup_body("a@example.com", PHONE, proof)).status_code == 400


def test_failed_signup_keeps_the_proof_usable(api, make_user, verify_phone):
    make_user("taken@example.com")
    proof = verify_phone(PHONE)
    assert "already exists" in api("POST", "/auth/signup", json=signup_body("taken@example.com", PHONE, proof)).text
    assert api("POST", "/auth/signup", json=signup_body("free@example.com", PHONE, proof)).status_code == 201


def test_phone_formatting_does_not_matter(api, verify_phone, sql):
    proof = verify_phone("+91 98765-00001")
    assert api("POST", "/auth/signup", json=signup_body("a@example.com", PHONE, proof)).status_code == 201
    assert sql("SELECT phone FROM users")[0]["phone"] == PHONE


def test_signup_login_and_me_still_work(api, make_user):
    make_user()
    response = login(api)
    assert response.status_code == 200
    me = api("GET", "/auth/me", session_of(response)).json()
    assert (me["email"], me["role"], me["business_name"]) == ("owner@example.com", "user", "Test Business")


# --- Password reset ----------------------------------------------------------


@pytest.mark.parametrize("header", ["Origin", "Referer", "Host", "X-Forwarded-Host"])
def test_reset_link_ignores_request_headers(api, make_user, emails, header):
    make_user()
    sent = api("POST", "/auth/forgot-password", json={"email": "owner@example.com"}, headers={header: "http://evil.test"})
    if header == "Origin":  # Other websites may not even ask for it.
        assert (sent.status_code, emails) == (403, [])
        return
    assert len(emails) == 1
    assert emails[0]["reset_url"].startswith("http://frontend.test/#/reset-password?token=")


def test_forgot_password_does_not_reveal_accounts(api, make_user, emails):
    make_user()
    known = api("POST", "/auth/forgot-password", json={"email": "owner@example.com"})
    unknown = api("POST", "/auth/forgot-password", json={"email": "nobody@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert len(emails) == 1


def test_reset_link_changes_password_once(api, make_user, emails):
    make_user()
    api("POST", "/auth/forgot-password", json={"email": "owner@example.com"})
    body = {"token": token_in(emails[0]), "new_password": "Changed-pass-2"}
    assert api("POST", "/auth/reset-password", json=body).status_code == 200
    assert login(api).status_code == 401
    assert login(api, password="Changed-pass-2").status_code == 200
    assert api("POST", "/auth/reset-password", json={**body, "new_password": "Third-pass-3"}).status_code == 400


def test_session_and_reset_tokens_are_not_interchangeable(api, make_user, emails):
    session = make_user()
    api("POST", "/auth/forgot-password", json={"email": "owner@example.com"})
    assert api("POST", "/auth/reset-password", json={"token": session, "new_password": "Changed-2x"}).status_code == 400
    assert api("GET", "/auth/me", token_in(emails[0])).status_code == 401


# --- Rate limits -------------------------------------------------------------


def test_login_is_limited_then_recovers(api, make_user, sql):
    make_user()
    for _ in range(10):
        assert login(api, password="wrong").status_code == 401
    blocked = login(api)
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
    assert 0 < int(blocked.headers["Retry-After"]) <= 900
    sql("UPDATE rate_limit_counters SET expires_at = now() - interval '1 second'")
    assert login(api).status_code == 200


def test_successful_login_resets_the_counter(api, make_user):
    make_user()
    for _ in range(3):
        for _ in range(8):
            login(api, password="wrong")
        assert login(api).status_code == 200


def test_login_limit_does_not_affect_other_accounts(api, make_user):
    make_user("a@example.com")
    make_user("b@example.com")
    for _ in range(11):
        login(api, "a@example.com", "wrong")
    assert login(api, "b@example.com").status_code == 200


def test_spoofed_forwarded_header_does_not_bypass_limits(api):
    codes = [
        api("POST", "/auth/login", json={"email": "x@example.com", "password": "w"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code
        for i in range(11)
    ]
    assert codes[-1] == 429


def test_otp_sending_is_limited_per_phone_in_any_format(api, twilio):
    formats = [PHONE, "+91 98765 00001", "0091 9876500001", "+91-98765-00001", "whatsapp:+919876500001"]
    for phone in formats:
        assert api("POST", "/auth/send-otp", json={"phone": phone}).status_code == 200
    assert api("POST", "/auth/send-otp", json={"phone": PHONE}).status_code == 429
    assert len(twilio.messages) == 5


def test_otp_checking_is_limited(api):
    codes = [api("POST", "/auth/verify-otp", json={"phone": PHONE, "otp": "123456"}).status_code for _ in range(16)]
    assert codes == [400] * 15 + [429]


@pytest.mark.parametrize("email", ["owner@example.com", "nobody@example.com"])
def test_forgot_password_is_limited_alike_for_unknown_accounts(api, make_user, email):
    make_user()
    codes = [api("POST", "/auth/forgot-password", json={"email": email}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_reset_password_is_limited(api):
    body = {"token": "not-a-real-token", "new_password": "Whatever-1"}
    codes = [api("POST", "/auth/reset-password", json=body).status_code for _ in range(21)]
    assert codes == [400] * 20 + [429]


def test_rate_limit_table_holds_no_personal_data(api, sql):
    login(api, "private@example.com", "wrong")
    assert "private" not in str(sql("SELECT key FROM rate_limit_counters"))

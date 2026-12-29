"""Google connection lifecycle, linking, tenant isolation and failure handling."""
import base64
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import jwt

from app.core.google_client import ACCOUNTS_URL, BUSINESS_SCOPE, REVOKE_URL, TOKEN_URL

ACCOUNT = "accounts/111"
G1, G2 = "locations/1001", "locations/1002"


class FakeGoogle:
    """Behaves like Google's endpoints; tests change attributes to create failures."""

    def __init__(self):
        self.subject, self.email = "sub-1", "owner@gmail.test"
        self.scope = f"openid email {BUSINESS_SCOPE}"
        self.grant_valid = True
        self.refresh_token = "refresh-secret-1"
        self.access_tokens = set()
        self.issued = 0
        self.audience = "test-client-id"
        self.api_error = None
        self.token_error = None
        self.offline = False
        self.extra = {}
        self.requests, self.revoked = [], []
        self.paged = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url).split("?")[0]
        form = dict(httpx.QueryParams(request.content.decode()))
        self.requests.append((url, form))
        if self.offline:
            raise httpx.ConnectError("offline")
        if url == TOKEN_URL:
            return self._token(form)
        if url == REVOKE_URL:
            self.revoked.append(form["token"])
            return httpx.Response(200)
        if request.headers["Authorization"].removeprefix("Bearer ") not in self.access_tokens:
            return httpx.Response(401, json={"error": {"code": 401}})
        if self.api_error:
            return httpx.Response(self.api_error[0], json=self.api_error[1])
        if url == ACCOUNTS_URL:
            return httpx.Response(200, json={"accounts": [{"name": ACCOUNT, "accountName": "Biz", "type": "PERSONAL"}]})
        if ACCOUNT not in url:
            return httpx.Response(403, json={"error": {"code": 403}})
        items = [
            {"name": G1, "title": "Shop One", "storefrontAddress": {
                "addressLines": ["1 Road"], "locality": "Mumbai", "regionCode": "IN"}},
            {"name": G2, "title": "Service area only"},
        ]
        if not self.paged:
            return httpx.Response(200, json={"locations": items})
        if "pageToken" not in request.url.params:
            return httpx.Response(200, json={"locations": items[:1], "nextPageToken": "p2"})
        return httpx.Response(200, json={"locations": items[1:]})

    def _token(self, form) -> httpx.Response:
        if self.token_error:
            return httpx.Response(401, json={"error": self.token_error})
        if not self.grant_valid:
            return httpx.Response(400, json={"error": "invalid_grant"})
        self.issued += 1
        token = f"access-secret-{self.issued}"
        self.access_tokens.add(token)
        body = {"access_token": token, "expires_in": 3599, "scope": self.scope, **self.extra}
        if form["grant_type"] == "authorization_code":
            claims = {"iss": "https://accounts.google.com", "aud": self.audience,
                      "sub": self.subject, "email": self.email}
            body["id_token"] = jwt.encode(claims, "k")
            if self.refresh_token:
                body["refresh_token"] = self.refresh_token
        return httpx.Response(200, json=body)


@pytest.fixture
def google(client, monkeypatch):
    from app.core import google_client
    fake = FakeGoogle()
    monkeypatch.setattr(
        google_client, "build_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    )
    return fake


@pytest.fixture
def start(api):
    def run(token):
        url = api("POST", "/google/oauth/start", token).json()["authorization_url"]
        return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    return run


@pytest.fixture
def connect(api, start, google):
    def run(token):
        return api("POST", "/google/oauth/complete", token,
                   json={"code": "code-secret", "state": start(token)["state"]})
    return run


@pytest.fixture
def user(make_user):
    return make_user()


def link(api, token, google_location=G1, location_id=None, account=ACCOUNT):
    return api("POST", "/google/links", token,
               json={"account": account, "google_location": google_location, "location_id": location_id})


def own_locations(api, token):
    return api("GET", "/locations", token).json()


def status_of(api, token):
    return api("GET", "/google/status", token).json()


def age_tokens(sql):
    sql("UPDATE google_connections SET last_verified_at = now() - interval '1 hour', "
        "access_token_expires_at = now() - interval '1 second'")


# --- Connecting ---------------------------------------------------------------


def test_new_user_is_not_connected(api, user, google):
    assert status_of(api, user)["status"] == "not_connected"
    assert own_locations(api, user)[0]["status"] == "Not connected"
    overview = api("GET", "/analytics/overview", user).json()
    assert overview["connected_locations"] == 0
    assert overview["onboarding"]["connect_google"] is False


@pytest.mark.parametrize("method,path", [
    ("GET", "/status"), ("POST", "/oauth/start"), ("POST", "/oauth/complete"), ("POST", "/disconnect"),
    ("GET", "/accounts"), ("GET", "/locations?account=accounts/1"), ("POST", "/links"), ("DELETE", "/links/1"),
])
def test_every_endpoint_requires_login(api, method, path):
    assert api(method, f"/google{path}").status_code == 401


def test_authorization_url(start, user, google):
    query = start(user)
    assert query["redirect_uri"] == "http://frontend.test/"
    assert (query["access_type"], query["code_challenge_method"]) == ("offline", "S256")
    assert "consent" in query["prompt"]
    assert BUSINESS_SCOPE in query["scope"].split()


def test_connect_stores_only_encrypted_tokens(api, connect, user, google, sql):
    response = connect(user)
    assert response.status_code == 200
    assert (response.json()["status"], response.json()["google_email"]) == ("connected", "owner@gmail.test")
    assert "secret" not in response.text
    stored = str([dict(r) for r in sql("SELECT * FROM google_connections")])
    assert "secret" not in stored
    from app.core.token_crypto import decrypt
    assert decrypt(sql("SELECT refresh_token_encrypted t FROM google_connections")[0]["t"]) == "refresh-secret-1"


def test_pkce_verifier_matches_challenge(api, start, user, google):
    query = start(user)
    api("POST", "/google/oauth/complete", user, json={"code": "c", "state": query["state"]})
    verifier = google.requests[0][1]["code_verifier"]
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert digest == query["code_challenge"]


def test_state_is_single_use(api, start, user, google):
    body = {"code": "c", "state": start(user)["state"]}
    assert api("POST", "/google/oauth/complete", user, json=body).status_code == 200
    assert api("POST", "/google/oauth/complete", user, json=body).json()["code"] == "GOOGLE_AUTHORIZATION_EXPIRED"


def test_state_of_another_user_is_rejected(api, start, make_user, google):
    attacker, victim = make_user("attacker@example.com"), make_user("victim@example.com")
    state = start(attacker)["state"]
    assert api("POST", "/google/oauth/complete", victim, json={"code": "c", "state": state}).status_code == 400
    assert google.requests == []
    assert status_of(api, attacker)["status"] == status_of(api, victim)["status"] == "not_connected"


def test_expired_and_forged_states_are_rejected(api, start, user, google, sql):
    state = start(user)["state"]
    sql("UPDATE google_oauth_states SET expires_at = now() - interval '1 second'")
    for value in (state, "forged"):
        assert api("POST", "/google/oauth/complete", user, json={"code": "c", "state": value}).status_code == 400
    assert google.requests == []


@pytest.mark.parametrize("change,code", [
    ({"scope": "openid email"}, "GOOGLE_SCOPE_MISSING"),
    ({"refresh_token": None}, "GOOGLE_OFFLINE_ACCESS_MISSING"),
    ({"audience": "someone-else"}, "GOOGLE_UNAVAILABLE"),
    ({"grant_valid": False}, "GOOGLE_AUTHORIZATION_EXPIRED"),
    ({"token_error": "invalid_client"}, "GOOGLE_NOT_CONFIGURED"),
    ({"offline": True}, "GOOGLE_UNAVAILABLE"),
])
def test_incomplete_grants_do_not_connect(api, connect, user, google, change, code):
    for name, value in change.items():
        setattr(google, name, value)
    assert connect(user).json()["code"] == code
    assert status_of(api, user)["status"] == "not_connected"


@pytest.mark.parametrize("name", ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_TOKEN_ENCRYPTION_KEY"])
def test_missing_configuration_is_reported(api, user, google, monkeypatch, name):
    from app.core.config import settings
    monkeypatch.setattr(settings, name, "")
    response = api("POST", "/google/oauth/start", user)
    assert (response.status_code, response.json()["code"]) == (503, "GOOGLE_NOT_CONFIGURED")
    assert status_of(api, user)["configured"] is False


# --- Testing mode, expiry and revocation ----------------------------------------


@pytest.fixture
def connected_at(monkeypatch):
    """Stops the clock that expiry times are calculated with. The database has a clock of its own,
    which may differ, so expiry times are not compared with its now()."""
    from app.core import google_connection
    now = datetime(2026, 3, 1, 12, 0, 0, 123456, tzinfo=timezone.utc)
    monkeypatch.setattr(google_connection, "_now", lambda: now)
    return now


def refresh_token_expiry(sql):
    [row] = sql("SELECT refresh_token_expires_at FROM google_connections")
    return row["refresh_token_expires_at"]


def test_refresh_token_expiry_in_testing_mode(connect, user, google, sql, connected_at):
    connect(user)
    assert refresh_token_expiry(sql) == connected_at + timedelta(days=7)


def test_refresh_token_expiry_reported_by_google_wins(connect, user, google, sql, connected_at):
    google.extra = {"refresh_token_expires_in": 86400}
    connect(user)
    assert refresh_token_expiry(sql) == connected_at + timedelta(days=1)


def test_no_expiry_outside_testing_mode(connect, user, google, sql, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_TESTING_MODE", False)
    connect(user)
    assert refresh_token_expiry(sql) is None


def test_expired_access_token_is_refreshed(api, connect, user, google, sql):
    connect(user)
    age_tokens(sql)
    assert api("GET", "/google/accounts", user).status_code == 200
    assert google.requests[-2][1]["grant_type"] == "refresh_token"


def test_status_notices_revocation(api, connect, user, google, sql):
    connect(user)
    link(api, user)
    age_tokens(sql)
    google.grant_valid = False
    status = status_of(api, user)
    assert (status["status"], status["verified"]) == ("needs_reconnect", False)
    assert "Needs reconnect" in [l["status"] for l in own_locations(api, user)]
    assert api("GET", "/analytics/overview", user).json()["connected_locations"] == 0


def test_revocation_during_use_is_409_and_not_a_logout(api, connect, user, google):
    connect(user)
    google.access_tokens.clear()
    google.grant_valid = False
    response = api("GET", "/google/accounts", user)
    assert (response.status_code, response.json()["code"]) == (409, "GOOGLE_RECONNECT_REQUIRED")
    assert status_of(api, user)["status"] == "needs_reconnect"


@pytest.mark.parametrize("name,value", [("offline", True), ("token_error", "invalid_client")])
def test_outage_or_bad_configuration_does_not_kill_the_connection(api, connect, user, google, sql, name, value):
    connect(user)
    age_tokens(sql)
    setattr(google, name, value)
    status = status_of(api, user)
    assert (status["status"], status["verified"]) == ("connected", False)


def test_late_refusal_of_an_old_token_does_not_break_a_new_connection(client, api, connect, user, google, sql):
    """A request holding the old token learns it is dead after the user has reconnected."""
    from app.core import google_connection
    from app.core.database import AsyncSessionLocal
    connect(user)

    async def load():
        async with AsyncSessionLocal() as db:
            return await google_connection.get_connection(db, sql_business)

    sql_business = sql("SELECT business_id FROM google_connections")[0]["business_id"]
    stale = client.portal.call(load)
    connect(user)

    async def refuse():
        async with AsyncSessionLocal() as db:
            await google_connection._mark_needs_reconnect(db, stale, "EXPIRED_OR_REVOKED")

    client.portal.call(refuse)
    assert status_of(api, user)["status"] == "connected"


def test_lost_encryption_key_asks_to_reconnect_and_rotation_works(api, connect, user, google, sql, monkeypatch):
    from cryptography.fernet import Fernet
    from app.core.config import settings
    connect(user)
    age_tokens(sql)
    old, new = settings.GOOGLE_TOKEN_ENCRYPTION_KEY, Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "GOOGLE_TOKEN_ENCRYPTION_KEY", new)
    assert status_of(api, user)["status"] == "needs_reconnect"
    monkeypatch.setattr(settings, "GOOGLE_TOKEN_ENCRYPTION_KEY", f"{new},{old}")
    assert status_of(api, user)["status"] == "connected"


def test_reconnect_same_account_keeps_links_and_grant(api, connect, user, google, sql):
    connect(user)
    link(api, user)
    age_tokens(sql)
    google.grant_valid = False
    status_of(api, user)
    google.grant_valid, google.refresh_token = True, "refresh-secret-2"
    status = connect(user).json()
    assert status["status"] == "connected"
    assert len(status["links"]) == 1
    assert "Connected" in [l["status"] for l in own_locations(api, user)]
    assert google.revoked == []


def test_reconnect_other_account_drops_links_and_revokes_old(api, connect, user, google):
    connect(user)
    link(api, user)
    google.subject, google.refresh_token = "sub-2", "refresh-secret-2"
    assert connect(user).json()["links"] == []
    assert {l["status"] for l in own_locations(api, user)} == {"Not connected"}
    assert google.revoked == ["refresh-secret-1"]


# --- Disconnecting --------------------------------------------------------------


def test_disconnect_removes_everything_and_revokes(api, connect, user, google, sql):
    connect(user)
    link(api, user)
    assert api("POST", "/google/disconnect", user).json() == {"revoked_at_google": True}
    assert google.revoked == ["refresh-secret-1"]
    assert sql("SELECT * FROM google_connections") == []
    assert sql("SELECT * FROM google_location_links") == []
    assert [l["status"] for l in own_locations(api, user)] == ["Not connected"] * 2


def test_disconnect_works_while_google_is_down_and_says_so(api, connect, user, google, sql):
    connect(user)
    google.offline = True
    assert api("POST", "/google/disconnect", user).json() == {"revoked_at_google": False}
    assert sql("SELECT * FROM google_connections") == []


def test_disconnect_keeps_a_grant_shared_with_another_business(api, connect, make_user, google):
    a, b = make_user("a@example.com"), make_user("b@example.com")
    connect(a)
    connect(b)
    assert api("POST", "/google/disconnect", a).json() == {"revoked_at_google": False}
    assert google.revoked == []
    assert status_of(api, b)["status"] == "connected"


# --- Accounts, locations and links ----------------------------------------------


def test_list_accounts_and_paged_locations(api, connect, user, google):
    connect(user)
    google.paged = True
    assert api("GET", "/google/accounts", user).json() == [
        {"name": ACCOUNT, "display_name": "Biz", "type": "PERSONAL"}]
    locations = api("GET", f"/google/locations?account={ACCOUNT}", user).json()
    assert [l["name"] for l in locations] == [G1, G2]


def test_link_existing_location(api, connect, user, google):
    connect(user)
    location_id = own_locations(api, user)[0]["id"]
    assert link(api, user, location_id=location_id).status_code == 201
    assert [l["status"] for l in own_locations(api, user)] == ["Connected"]
    assert api("GET", "/analytics/overview", user).json()["onboarding"]["connect_google"] is True


def test_link_creates_location_from_google(api, connect, user, google):
    connect(user)
    link(api, user)
    created = own_locations(api, user)[-1]
    assert (created["name"], created["city"], created["country"]) == ("Shop One", "Mumbai", "India")
    assert link(api, user, G2).status_code == 201  # Has no storefront address


def test_duplicate_links_are_refused(api, connect, user, google):
    connect(user)
    location_id = own_locations(api, user)[0]["id"]
    link(api, user, G1, location_id)
    assert link(api, user, G1).status_code == 409
    assert link(api, user, G2, location_id).status_code == 409
    assert len(own_locations(api, user)) == 1


def test_unlink_keeps_the_location(api, connect, user, google):
    connect(user)
    location_id = link(api, user).json()["location_id"]
    assert api("DELETE", f"/google/links/{location_id}", user).status_code == 204
    assert [l["status"] for l in own_locations(api, user)] == ["Not connected"] * 2


def test_deleting_a_linked_location_removes_the_link(api, connect, user, google):
    connect(user)
    location_id = link(api, user).json()["location_id"]
    assert api("DELETE", f"/locations/{location_id}", user).status_code == 204
    assert status_of(api, user)["links"] == []


def test_location_google_does_not_list_cannot_be_linked(api, connect, user, google):
    connect(user)
    assert link(api, user, "locations/999").status_code == 404
    assert link(api, user, account="accounts/222").status_code == 403


@pytest.mark.parametrize("account", ["accounts/1/../2", "https://evil.test", "accounts/x", ""])
def test_malformed_account_never_reaches_google(api, connect, user, google, account):
    connect(user)
    before = len(google.requests)
    assert api("GET", "/google/locations", user, params={"account": account}).status_code == 422
    assert link(api, user, account=account).status_code == 422
    assert len(google.requests) == before


def test_status_cannot_be_faked_through_the_locations_api(api, user):
    location_id = own_locations(api, user)[0]["id"]
    api("PUT", f"/locations/{location_id}", user, json={"status": "Connected"})
    assert own_locations(api, user)[0]["status"] == "Not connected"


@pytest.mark.parametrize("http_status,detail,code", [
    (429, {"reason": "RATE_LIMIT_EXCEEDED", "metadata": {"quota_limit_value": "0"}}, "GOOGLE_API_NOT_APPROVED"),
    (429, {"reason": "RATE_LIMIT_EXCEEDED", "metadata": {"quota_limit_value": "300"}}, "GOOGLE_RATE_LIMITED"),
    (403, {"reason": "SERVICE_DISABLED"}, "GOOGLE_API_NOT_APPROVED"),
    (403, {"reason": "OTHER"}, "GOOGLE_PERMISSION_DENIED"),
    (403, {"reason": "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}, "GOOGLE_RECONNECT_REQUIRED"),
    (500, {}, "GOOGLE_UNAVAILABLE"),
])
def test_google_api_errors_are_explained(api, connect, user, google, http_status, detail, code):
    connect(user)
    google.api_error = (http_status, {"error": {"details": [detail]}})
    assert api("GET", "/google/accounts", user).json()["code"] == code


# --- Isolation and secrecy ------------------------------------------------------


def test_tenants_cannot_touch_each_other(api, connect, make_user, google):
    a, b = make_user("a@example.com"), make_user("b@example.com")
    connect(a)
    linked = link(api, a).json()["location_id"]

    assert status_of(api, b)["status"] == "not_connected"
    assert api("GET", "/google/accounts", b).json()["code"] == "GOOGLE_NOT_CONNECTED"
    assert api("DELETE", f"/google/links/{linked}", b).status_code == 404
    api("POST", "/google/disconnect", b)
    google.subject = "sub-b"
    connect(b)
    assert link(api, b, location_id=own_locations(api, a)[0]["id"]).status_code == 404
    assert len(status_of(api, a)["links"]) == 1
    assert status_of(api, a)["status"] == "connected"


def test_secrets_never_reach_the_logs(api, connect, user, google, sql, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    connect(user)
    age_tokens(sql)
    api("GET", "/google/accounts", user)
    age_tokens(sql)
    google.token_error = "invalid_client"
    api("GET", "/google/accounts", user)
    api("POST", "/google/disconnect", user)
    assert "Google token endpoint failed" in caplog.text
    output = caplog.text + "".join(capsys.readouterr())
    for secret in ("refresh-secret", "access-secret", "code-secret", "test-client-secret"):
        assert secret not in output

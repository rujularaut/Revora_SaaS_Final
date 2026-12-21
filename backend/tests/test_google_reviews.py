"""Google reviews client and the schema behind it. Google is simulated throughout."""
import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest

from app.core import google_client, google_reviews
from app.core.google_client import GoogleError, Unauthorized
from tests.conftest import alembic, session_of
from tests.test_google import ACCOUNT, G1, G2, age_tokens, connect, google, link, start, status_of, user  # noqa: F401

URL = f"https://mybusiness.googleapis.com/v4/{ACCOUNT}/{G1}/reviews"
HINDI = "आपकी समीक्षा के लिए धन्यवाद"
EMOJI = "Thank you 🙏👨‍👩‍👧"
MIXED = "Thanks धन्यवाद நன்றி شكرا 🙏"
FULL_REVIEW = {
    "name": f"{ACCOUNT}/{G1}/reviews/r1", "reviewId": "r1", "starRating": "FOUR", "comment": HINDI,
    "reviewer": {"displayName": "Asha", "profilePhotoUrl": "https://photo.test"},
    "createTime": "2026-01-02T03:04:05.123456789Z", "updateTime": "2026-02-03T04:05:06Z",
    "reviewReply": {"comment": "Thanks", "updateTime": "2026-02-04T00:00:00Z",
                    "reviewReplyState": "REJECTED", "policyViolation": "OFF_TOPIC"},
}


def review(review_id="r1", **changes):
    return {"reviewId": review_id, "starRating": "FIVE", "createTime": "2026-01-01T00:00:00Z",
            "updateTime": "2026-01-01T00:00:00Z", **changes}


def api_error(status, reason=None, headers=None, **metadata):
    details = [{"reason": reason, "metadata": metadata}] if reason else []
    return httpx.Response(status, headers=headers, json={"error": {"code": status, "details": details}})


#: No test needs more. Fails a runaway loop at once instead of hanging.
MAX_REQUESTS, MAX_SECONDS = 50, 30


class Script:
    """Answers requests from a list (the last entry repeats) and records them."""

    def __init__(self, *answers):
        self.answers, self.requests, self.sleeps = list(answers), [], []

    def handle(self, request):
        self.requests.append(request)
        assert len(self.requests) <= MAX_REQUESTS, "runaway loop"
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def script(monkeypatch):
    def run(*answers):
        fake = Script(*answers)

        async def sleep(seconds):
            fake.sleeps.append(seconds)

        monkeypatch.setattr(google_reviews, "_sleep", sleep)
        monkeypatch.setattr(
            google_client, "build_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
        )
        return fake
    return run


def list_page(page_token=""):
    return asyncio.run(google_reviews.list_reviews("tok-secret", ACCOUNT, G1, page_token))


def reply(text="Thanks", review_id="r1"):
    return asyncio.run(google_reviews.update_reply("tok-secret", ACCOUNT, G1, review_id, text))


def failure(action):
    with pytest.raises(GoogleError) as caught:
        action()
    return caught.value


# --- Requests and parsing --------------------------------------------------------


def test_list_request(script):
    fake = script(httpx.Response(200, json={}))
    list_page("next/page+token=")
    request = fake.requests[0]
    assert (request.method, str(request.url).split("?")[0]) == ("GET", URL)
    assert dict(request.url.params) == {
        "pageSize": "50", "orderBy": "updateTime desc", "pageToken": "next/page+token="}
    assert request.headers["Authorization"] == "Bearer tok-secret"
    assert "tok-secret" not in str(request.url)


def test_first_page_has_no_page_token(script):
    fake = script(httpx.Response(200, json={}))
    list_page()
    assert "pageToken" not in fake.requests[0].url.params


def test_review_is_parsed(script):
    script(httpx.Response(200, json={
        "reviews": [FULL_REVIEW], "averageRating": 4, "totalReviewCount": 1, "nextPageToken": "n"}))
    page = list_page()
    assert (page.skipped, page.next_page_token, page.total_count, page.average_rating) == (0, "n", 1, 4.0)
    parsed = page.reviews[0]
    assert (parsed.review_id, parsed.reviewer_name, parsed.rating, parsed.comment) == ("r1", "Asha", 4, HINDI)
    assert parsed.created_at == datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone.utc)
    assert (parsed.reply.comment, parsed.reply.state, parsed.reply.violation) == ("Thanks", "REJECTED", "OFF_TOPIC")


@pytest.mark.parametrize("stars,rating", [("ONE", 1), ("TWO", 2), ("THREE", 3), ("FOUR", 4), ("FIVE", 5)])
def test_star_ratings(script, stars, rating):
    script(httpx.Response(200, json={"reviews": [review(starRating=stars)]}))
    assert list_page().reviews[0].rating == rating


def test_sparse_and_unknown_values(script):
    script(httpx.Response(200, json={"reviews": [
        review("a", reviewer={"isAnonymous": True, "displayName": "A Google User"}),
        review("b", reviewReply={"comment": "x", "reviewReplyState": "NEW_STATE", "policyViolation": "Y"}),
    ]}))
    anonymous, replied = list_page().reviews
    assert (anonymous.reviewer_name, anonymous.comment, anonymous.reply) == (None, "", None)
    assert (replied.reply.state, replied.reply.violation, replied.reply.updated_at) == (None, None, None)


def test_unreadable_reviews_are_counted_not_hidden(script):
    script(httpx.Response(200, json={"reviews": [
        review("ok"), review("a", starRating="STAR_RATING_UNSPECIFIED"), review("b", createTime="soon"),
        review("c", updateTime="2026-01-01T00:00:00"), review("d/e"), review(".."), review(None), "text",
    ]}))
    page = list_page()
    assert ([r.review_id for r in page.reviews], page.skipped) == (["ok"], 7)


def test_an_empty_location_and_an_unreadable_answer_differ(script):
    """A broken answer must never look like a location without reviews."""
    script(httpx.Response(200, json={}))
    assert list_page().reviews == []
    for broken in (httpx.Response(200, text="<html>"), httpx.Response(200, json=[])):
        script(broken)
        assert failure(list_page).code == "GOOGLE_UNAVAILABLE"


@pytest.mark.parametrize("account,location", [
    ("accounts/1/../2", G1), ("accounts/1\n", G1), (ACCOUNT, "locations/1/reviews"), (ACCOUNT, "locations/x"), ("", ""),
])
def test_malformed_names_never_reach_google(script, account, location):
    fake = script(httpx.Response(200, json={}))
    with pytest.raises(ValueError):
        asyncio.run(google_reviews.list_reviews("t", account, location))
    with pytest.raises(ValueError):
        asyncio.run(google_reviews.update_reply("t", account, location, "r1", "x"))
    assert fake.requests == []


# --- Replies ------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["Thank you!", HINDI, EMOJI, MIXED, 'Quote " \\ \n new line'])
def test_reply_request(script, text):
    fake = script(httpx.Response(200, json={
        "comment": text, "updateTime": "2026-01-01T00:00:00Z", "reviewReplyState": "PENDING"}))
    result = reply(f"  {text}\n")
    request = fake.requests[0]
    assert (request.method, str(request.url)) == ("PUT", f"{URL}/r1/reply")
    assert json.loads(request.content) == {"comment": text}
    assert (result.comment, result.state) == (text, "PENDING")


def test_review_id_is_escaped(script):
    fake = script(httpx.Response(200, json={}))
    assert reply(review_id="a?b#c%d").state is None
    assert str(fake.requests[0].url) == f"{URL}/a%3Fb%23c%25d/reply"


@pytest.mark.parametrize("character,size", [("a", 1), ("é", 2), ("ध", 3), ("🙏", 4)])
def test_reply_limit_counts_bytes(script, character, size):
    fake = script(httpx.Response(200, json={}))
    fits = character * (4096 // size)
    reply(fits)
    assert failure(lambda: reply(fits + character)).code == "GOOGLE_REPLY_TOO_LONG"
    assert len(fake.requests) == 1


def test_mixed_reply_at_the_exact_limit(script):
    script(httpx.Response(200, json={}))
    text = MIXED + "a" * (4096 - len(MIXED.encode()))
    assert len(text.encode()) == 4096 and len(text) < 4096
    reply(text)
    assert failure(lambda: reply(text + "a")).code == "GOOGLE_REPLY_TOO_LONG"


@pytest.mark.parametrize("text", ["", "  \n\t ", "a\x00b", "cut \ud83d"])
def test_invalid_replies_are_refused(script, text):
    fake = script(httpx.Response(200, json={}))
    assert failure(lambda: reply(text)).code == "GOOGLE_REPLY_INVALID"
    assert fake.requests == []


# --- Failures -------------------------------------------------------------------------


@pytest.mark.parametrize("answer,code,attempts", [
    (api_error(400), "GOOGLE_REQUEST_REJECTED", 1),
    (api_error(403), "GOOGLE_PERMISSION_DENIED", 1),
    (api_error(403, "SERVICE_DISABLED"), "GOOGLE_API_NOT_APPROVED", 1),
    (api_error(429, "RATE_LIMIT_EXCEEDED", quota_limit_value="0"), "GOOGLE_API_NOT_APPROVED", 1),
    (api_error(404), "GOOGLE_NOT_FOUND", 1),
    (api_error(429, "RATE_LIMIT_EXCEEDED", quota_limit_value="300"), "GOOGLE_RATE_LIMITED", 4),
    (api_error(500), "GOOGLE_UNAVAILABLE", 4),
    (api_error(503), "GOOGLE_UNAVAILABLE", 4),
    (httpx.ReadTimeout("x"), "GOOGLE_TIMEOUT", 4),
    (httpx.ConnectError("x"), "GOOGLE_UNAVAILABLE", 4),
])
def test_read_failures(script, answer, code, attempts):
    fake = script(answer)
    assert failure(list_page).code == code
    assert (len(fake.requests), len(fake.sleeps)) == (attempts, attempts - 1)


@pytest.mark.parametrize("answer,code,attempts", [
    (api_error(404), "GOOGLE_NOT_FOUND", 1),
    (api_error(403), "GOOGLE_PERMISSION_DENIED", 1),
    # Certainly not processed: safe to repeat.
    (api_error(429), "GOOGLE_RATE_LIMITED", 4),
    (httpx.ConnectError("x"), "GOOGLE_UNAVAILABLE", 4),
    (httpx.ConnectTimeout("x"), "GOOGLE_TIMEOUT", 4),
    # Possibly published: never repeated.
    (httpx.ReadTimeout("x"), "GOOGLE_REPLY_UNCONFIRMED", 1),
    (httpx.RemoteProtocolError("x"), "GOOGLE_REPLY_UNCONFIRMED", 1),
    (api_error(500), "GOOGLE_REPLY_UNCONFIRMED", 1),
    (api_error(503), "GOOGLE_REPLY_UNCONFIRMED", 1),
])
def test_reply_failures(script, answer, code, attempts):
    fake = script(answer)
    assert failure(reply).code == code
    assert len(fake.requests) == attempts


@pytest.mark.parametrize("answer", [api_error(401), api_error(403, "ACCESS_TOKEN_SCOPE_INSUFFICIENT")])
def test_rejected_token_is_left_to_the_connection(script, answer):
    fake = script(answer)
    for action in (list_page, reply):
        with pytest.raises(Unauthorized):
            action()
    assert len(fake.requests) == 2


def test_temporary_failure_recovers(script):
    script(httpx.ReadTimeout("x"), api_error(502), httpx.Response(200, json={"reviews": [review()]}))
    assert len(list_page().reviews) == 1


def test_backoff_grows_and_is_random_and_bounded(script, monkeypatch):
    ceilings = []
    monkeypatch.setattr(google_reviews.random, "uniform", lambda low, high: ceilings.append((low, high)) or high)
    script(api_error(503))
    failure(list_page)
    assert ceilings == [(0, 1), (0, 2), (0, 4)]


@pytest.mark.parametrize("header,sleeps", [("7", [7.0] * 3), ("3600", []), ("soon", None)])
def test_retry_after(script, header, sleeps):
    fake = script(api_error(429, headers={"Retry-After": header}))
    assert failure(list_page).code == "GOOGLE_RATE_LIMITED"
    assert fake.sleeps == sleeps if sleeps is not None else len(fake.sleeps) == 3


def test_nothing_sensitive_is_logged(script, caplog):
    caplog.set_level("INFO", logger="app")
    script(httpx.Response(403, json={"error": {"message": f"tok-secret {HINDI}", "details": [{"reason": "X"}]}}))
    failure(list_page)
    script(httpx.ReadTimeout("tok-secret"))
    failure(lambda: reply(HINDI))
    script(httpx.Response(200, json={"reviews": [review(starRating="private text")]}))
    list_page()
    assert len(caplog.records) >= 3
    assert "tok-secret" not in caplog.text and HINDI not in caplog.text and "private text" not in caplog.text


# --- With the stored connection ----------------------------------------------------------


class ReviewsAtGoogle:
    """Adds review endpoints to the simulated Google of test_google.py."""

    def __init__(self, google):
        self.google, self.base = google, google.handle
        self.pages = {"": ([review("r1")], "p2"), "p2": ([review("r2")], "p3"), "p3": ([review("r3")], "")}
        self.calls, self.before_call = [], lambda number: None
        google.handle = self.handle

    def handle(self, request):
        if request.url.host != "mybusiness.googleapis.com":
            return self.base(request)
        self.before_call(len(self.calls) + 1)
        self.calls.append((request.method, request.url.path, request.url.params.get("pageToken", "")))
        assert len(self.calls) <= MAX_REQUESTS, "runaway loop"
        if request.headers["Authorization"].removeprefix("Bearer ") not in self.google.access_tokens:
            return httpx.Response(401, json={"error": {"code": 401}})
        if request.method == "PUT":
            return httpx.Response(200, json=json.loads(request.content))
        reviews, following = self.pages[request.url.params.get("pageToken", "")]
        return httpx.Response(200, json={"reviews": reviews, "nextPageToken": following})


@pytest.fixture
def at_google(google):  # noqa: F811
    return ReviewsAtGoogle(google)


@pytest.fixture
def in_db(client):
    """Run an async function with a database session on the app's event loop."""
    from app.core.database import AsyncSessionLocal

    def run(function):
        async def main():
            async with AsyncSessionLocal() as db:
                return await asyncio.wait_for(function(db), MAX_SECONDS)
        return client.portal.call(main)
    return run


async def first_link(db, location=G1):
    from sqlalchemy import select
    from app.models.google import GoogleLocationLink
    return (await db.execute(
        select(GoogleLocationLink).where(GoogleLocationLink.google_location_name == location)
    )).scalars().first()


async def collect(db, location=G1):
    ids = []
    async for page in google_reviews.review_pages(await first_link(db, location)):
        ids += [r.review_id for r in page.reviews]
    return ids


@pytest.fixture
def linked(api, connect, user, google, sql):  # noqa: F811
    connect(user)
    assert link(api, user).status_code == 201
    # Linked before the simulated reviews were written: earlier ones are not imported.
    sql("UPDATE google_location_links SET created_at = '2000-01-01'")
    return user


def test_all_pages_are_read_for_each_linked_location(api, linked, at_google, in_db):
    assert link(api, linked, G2).status_code == 201
    for location in (G1, G2):
        at_google.calls.clear()
        assert in_db(lambda db: collect(db, location)) == ["r1", "r2", "r3"]
        path = f"/v4/{ACCOUNT}/{location}/reviews"
        assert at_google.calls == [("GET", path, ""), ("GET", path, "p2"), ("GET", path, "p3")]


def test_expired_token_is_refreshed_before_use(linked, at_google, google, in_db, sql):  # noqa: F811
    age_tokens(sql)
    issued = google.issued
    assert in_db(collect) == ["r1", "r2", "r3"]
    assert (google.issued, len(at_google.calls)) == (issued + 1, 3)


def test_token_rejected_between_pages_repeats_only_that_page(linked, at_google, google, in_db):  # noqa: F811
    at_google.before_call = lambda number: google.access_tokens.clear() if number == 2 else None
    assert in_db(collect) == ["r1", "r2", "r3"]
    assert [call[2] for call in at_google.calls] == ["", "p2", "p2", "p3"]


def test_longer_cycles_of_page_tokens_end(linked, at_google, in_db):
    at_google.pages["p3"] = ([review("r3")], "p2")
    assert failure(lambda: in_db(collect)).code == "GOOGLE_UNAVAILABLE"
    assert [call[2] for call in at_google.calls] == ["", "p2", "p3"]


def test_endless_new_page_tokens_end_in_an_error(linked, at_google, in_db, monkeypatch):
    class Endless(dict):
        def __getitem__(self, token):
            return [review()], token + "x"

    at_google.pages = Endless()
    monkeypatch.setattr(google_reviews, "MAX_PAGES", 7)
    assert failure(lambda: in_db(collect)).code == "GOOGLE_UNAVAILABLE"
    assert len(at_google.calls) == 7


def test_a_listing_of_exactly_the_maximum_length_is_complete(linked, at_google, in_db, monkeypatch):
    monkeypatch.setattr(google_reviews, "MAX_PAGES", 3)
    assert in_db(collect) == ["r1", "r2", "r3"]


@pytest.mark.parametrize("token", [5, True, ["p2"], {"a": 1}, "x" * 5000])
def test_malformed_page_token_is_an_error_not_the_last_page(script, token):
    script(httpx.Response(200, json={"reviews": [review()], "nextPageToken": token}))
    assert failure(list_page).code == "GOOGLE_UNAVAILABLE"


@pytest.mark.parametrize("token", [None, ""])
def test_empty_page_token_means_last_page(script, token):
    script(httpx.Response(200, json={"reviews": [review()], "nextPageToken": token}))
    assert list_page().next_page_token == ""


def test_callers_unfinished_work_is_not_committed(linked, at_google, in_db, sql):
    from app.models.location import Location

    async def run(db):
        target = await first_link(db)
        (await db.get(Location, target.location_id)).name = "unfinished"
        await db.flush()
        pages = [page async for page in google_reviews.review_pages(target)]
        await db.rollback()
        return len(pages)

    age_tokens(sql)  # Forces a refresh, which commits
    assert in_db(run) == 3
    assert sql("SELECT 1 FROM locations WHERE name = 'unfinished'") == []


def test_revoked_grant_stops_and_asks_to_reconnect(api, linked, at_google, google, in_db):  # noqa: F811
    google.access_tokens.clear()
    google.grant_valid = False
    assert failure(lambda: in_db(collect)).code == "GOOGLE_RECONNECT_REQUIRED"
    assert status_of(api, linked)["status"] == "needs_reconnect"


def test_repeated_page_token_is_not_a_complete_listing(linked, at_google, in_db):
    at_google.pages["p2"] = ([review("r2")], "p2")  # Google repeats itself forever
    assert failure(lambda: in_db(collect)).code == "GOOGLE_UNAVAILABLE"
    assert [call[2] for call in at_google.calls] == ["", "p2"]


def test_publish_goes_to_the_linked_location_only(linked, at_google, in_db):
    from app.models.review import Review

    def publish(**changes):
        async def run(db):
            target = await first_link(db)
            values = dict(business_id=target.business_id, location_id=target.location_id,
                          google_location_name=G1, google_review_id="r1")
            return await google_reviews.publish_reply(target, Review(**{**values, **changes}), f" {MIXED} ")
        return in_db(run)

    assert publish().comment == MIXED
    assert at_google.calls == [("PUT", f"/v4/{ACCOUNT}/{G1}/reviews/r1/reply", "")]
    for wrong in ({"business_id": 999}, {"location_id": 999}, {"google_location_name": G2}, {"google_review_id": None}):
        assert failure(lambda: publish(**wrong)).code == "GOOGLE_REVIEW_NOT_LINKED"
    assert len(at_google.calls) == 1


def test_nothing_in_the_application_publishes_replies_yet():
    """Only synchronization uses the client, to read. Remove when publishing (2.6) is approved."""
    from tests.conftest import BACKEND
    files = [p for p in (BACKEND / "app").rglob("*.py") if p.name != "google_reviews.py"]
    texts = {p.name: p.read_text(encoding="utf-8") for p in files}
    assert [name for name, text in texts.items() if "google_reviews" in text] == ["google_review_sync.py"]
    assert [name for name, text in texts.items() if "publish_reply" in text or "update_reply" in text] == []


# --- Schema -------------------------------------------------------------------------------


GOOGLE_VALUES = {
    "google_location_name": G1, "google_review_id": "r1", "google_created_at": "now", "google_updated_at": "now",
    "google_synced_at": "now",
}


@pytest.fixture
def insert(api, make_user, sql):  # noqa: F811
    """Insert a review of business 1 (or others); returns True, or the violated constraint."""
    make_user()
    make_user("other@example.com")

    def run(**changes):
        from sqlalchemy.exc import IntegrityError
        values = {
            "created_at": "now", "updated_at": "now", "reviewer_name": "A", "avatar_initials": "A", "rating": 5,
            "text": "", "review_date": "", "sentiment": "Positive", "ai_draft": "", "user_action": "Pending",
            "reply_status": "Waiting", "action_status": "WAITING", "google_posting_status": "NOT_CONNECTED",
            "business_id": 1, "location_id": 1, **changes,
        }
        shown = ", ".join("now()" if v == "now" else f":{k}" for k, v in values.items())
        try:
            sql(f"INSERT INTO reviews ({', '.join(values)}) VALUES ({shown})",
                **{k: v for k, v in values.items() if v != "now"})
        except IntegrityError as err:
            return getattr(err.orig.__cause__, "constraint_name", str(err.orig))
        return True
    return run


def test_the_same_google_review_is_stored_once_per_business(insert):
    assert insert(**GOOGLE_VALUES) is True
    assert insert(**GOOGLE_VALUES) == "uq_reviews_google_review"
    assert insert(**{**GOOGLE_VALUES, "google_location_name": G2}) is True
    assert insert(**{**GOOGLE_VALUES, "business_id": 2, "location_id": 2}) is True
    assert insert() is insert() is True  # Reviews from elsewhere have no Google identity


@pytest.mark.parametrize("changes,constraint", [
    ({"location_id": 2}, "fk_reviews_location_business"),
    ({"rating": 0}, "ck_reviews_rating"),
    ({"rating": 6}, "ck_reviews_rating"),
    ({"google_review_id": "r1"}, "ck_reviews_google_identity"),
    ({"google_location_name": G1}, "ck_reviews_google_identity"),
    ({"google_reply_text": "x"}, "ck_reviews_google_identity"),
    ({**GOOGLE_VALUES, "google_review_id": ""}, "ck_reviews_google_identity"),
    ({**GOOGLE_VALUES, "google_location_name": f"{ACCOUNT}/{G1}"}, "ck_reviews_google_identity"),
    ({**GOOGLE_VALUES, "google_reply_state": "PENDING"}, "ck_reviews_google_reply"),
    ({**GOOGLE_VALUES, "google_reply_text": "x", "google_reply_state": "LIVE"}, "ck_reviews_google_reply"),
    ({**GOOGLE_VALUES, "google_reply_text": "x", "google_reply_violation": "SPAM"}, "ck_reviews_google_reply"),
    ({"google_posting_status": "POSTED", "google_posting_attempted_at": "now"}, "ck_reviews_google_posting"),
    ({**GOOGLE_VALUES, "google_posting_status": "POSTED"}, "ck_reviews_google_posting"),
    ({**GOOGLE_VALUES, "google_posting_status": "SENT"}, "ck_reviews_google_posting"),
])
def test_contradictory_rows_are_refused(insert, changes, constraint):
    assert insert(**changes) == constraint


def test_a_published_and_rejected_reply_can_be_stored(insert):
    assert insert(**GOOGLE_VALUES, google_posting_status="POSTED", google_posting_attempted_at="now",
                  google_posting_user_id=1, google_reply_text="x", google_reply_state="REJECTED",
                  google_reply_violation="OFF_TOPIC") is True


def test_link_to_another_tenants_location_is_refused(api, linked, make_user, sql):  # noqa: F811
    from sqlalchemy.exc import IntegrityError
    make_user("other@example.com")
    with pytest.raises(IntegrityError, match="fk_google_location_links_location_business"):
        sql("UPDATE google_location_links SET location_id = (SELECT max(id) FROM locations)")
    with pytest.raises(IntegrityError, match="ck_google_link_reviews_sync"):
        sql("UPDATE google_location_links SET reviews_sync_error = 'X'")


def test_deleting_a_location_through_the_api_deletes_its_reviews(api, make_user, sql, insert):
    token = api("POST", "/auth/login", json={"email": "owner@example.com", "password": "Original-pass-1"})
    assert insert(**GOOGLE_VALUES) is True
    assert api("GET", "/reviews", session_of(token)).json()["items"][0]["location_name"] == "Main Outlet"
    assert api("DELETE", "/locations/1", session_of(token)).status_code == 204
    assert sql("SELECT 1 FROM reviews") == []


def test_migration_keeps_existing_reviews_links_and_connections(api, linked, sql):
    def snapshot():
        return [
            [dict(r) for r in sql(f"SELECT {columns} FROM {table} ORDER BY id")]
            for table, columns in (
                ("reviews", "id, updated_at, reviewer_name, text, rating, final_reply_text, action_status, "
                            "google_posting_status, location_id, business_id"),
                ("google_location_links", "id, updated_at, business_id, connection_id, location_id, "
                                          "google_account_name, google_location_name, title"),
                ("google_connections", "*"), ("locations", "*"),
                ("users", "id, created_at, updated_at, email, hashed_password, full_name, phone, country, role, is_active, session_key, "
                          "current_plan_slug, subscription_status, subscription_renews_at"),
            )
        ]

    alembic("downgrade", "b8d5f0e3c2a4")
    try:
        assert "reviews_synced_at" not in dict(sql("SELECT * FROM google_location_links")[0])
        for status in ("WAITING", "APPROVED", "EDITED", "SKIPPED"):
            sql("""INSERT INTO reviews (created_at, updated_at, reviewer_name, avatar_initials, rating, text, review_date,
                   sentiment, ai_draft, user_action, reply_status, final_reply_text, action_status,
                   google_posting_status, location_id, business_id)
                   SELECT now(), now(), 'Old', 'O', 1, :text, 'Just now', 'Negative', 'd', 'YES', 'Approved', 'f', :s,
                   'NOT_CONNECTED', min(id), min(business_id) FROM locations""", s=status, text=MIXED)
        before = snapshot()
    finally:
        alembic("upgrade", "head")
    assert len(before[0]) == 4 and len(before[1]) == len(before[2]) == 1
    assert snapshot() == before
    alembic("downgrade", "b8d5f0e3c2a4")
    alembic("upgrade", "head")
    assert snapshot() == before
    assert len(api("GET", "/reviews", linked).json()["items"]) == 4

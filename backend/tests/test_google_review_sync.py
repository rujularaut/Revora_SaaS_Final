"""Synchronizing one linked location. Google is simulated; the database is temporary."""
import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core import google_review_sync, google_reviews
from app.core.google_client import GoogleError
from tests.test_google import ACCOUNT, G1, G2, age_tokens, connect, google, link, own_locations, start, user  # noqa: F401
from tests.test_google_reviews import HINDI, ReviewsAtGoogle, api_error, linked, review  # noqa: F401

NOW = datetime.now(timezone.utc)


class Listing(ReviewsAtGoogle):
    """Adds the total count, and answers that replace a page (`once`: one time each)."""

    def __init__(self, fake):
        super().__init__(fake)
        self.total, self.answers, self.once = None, {}, {}

    def handle(self, request):
        answer = super().handle(request)
        if request.url.host != "mybusiness.googleapis.com" or answer.status_code != 200:
            return answer
        token = request.url.params.get("pageToken", "")
        if self.once.get(token):
            return self.once[token].pop(0)
        if token in self.answers:
            if isinstance(self.answers[token], Exception):
                raise self.answers[token]
            return self.answers[token]
        total = self.total if self.total is not None else sum(len(reviews) for reviews, _ in self.pages.values())
        return httpx.Response(200, json={**answer.json(), **({"totalReviewCount": total} if total != "absent" else {})})

    def only(self, *reviews):
        self.pages = {"": (list(reviews), "")}


@pytest.fixture
def at_google(google, monkeypatch):  # noqa: F811
    async def no_sleep(seconds):
        pass

    monkeypatch.setattr(google_reviews, "_sleep", no_sleep)
    return Listing(google)


@pytest.fixture
def sync(api, linked, at_google, sql):  # noqa: F811
    """Synchronize the location linked to G1 through the endpoint."""
    location_id = sql("SELECT location_id FROM google_location_links")[0]["location_id"]

    def run(expected=200, token=linked, location_id=location_id):
        response = api("POST", f"/google/links/{location_id}/sync-reviews", token)
        assert response.status_code == expected, response.text
        return response.json()
    return run


@pytest.fixture
def stored(sql):
    return lambda: {r["google_review_id"]: dict(r) for r in sql("SELECT * FROM reviews ORDER BY id")}


@pytest.fixture
def state(sql):
    def run():
        row = sql("SELECT * FROM google_location_links ORDER BY id")[0]
        return {k.removeprefix("reviews_"): row[k] for k in row if k.startswith("reviews_")}
    return run


def counts(result):
    return tuple(result[k] for k in ("total", "created", "updated", "unchanged", "not_returned"))


# --- Success -------------------------------------------------------------------


def test_all_pages_are_stored(sync, at_google, stored, state, sql):
    result = sync()
    assert counts(result) == (3, 3, 0, 0, 0)
    rows = stored()
    assert set(rows) == {"r1", "r2", "r3"}
    assert [call[2] for call in at_google.calls] == ["", "p2", "p3"]
    after = state()
    assert after["sync_error"] is None and after["sync_started_at"] >= NOW
    assert after["synced_at"] == after["sync_finished_at"] > after["sync_started_at"]
    assert {r["google_synced_at"] for r in rows.values()} == {after["sync_started_at"]}
    location = sql("SELECT location_id l, business_id b FROM google_location_links")[0]
    assert {(r["location_id"], r["business_id"]) for r in rows.values()} == {(location["l"], location["b"])}


def test_every_google_field_is_stored(sync, at_google, stored):
    at_google.only(review(
        "r1", starRating="TWO", comment=HINDI, reviewer={"displayName": "asha rao"},
        createTime="2026-01-02T03:04:05.123456789Z", updateTime="2026-02-03T04:05:06Z",
        reviewReply={"comment": "Thanks 🙏", "updateTime": "2026-02-04T00:00:00Z",
                     "reviewReplyState": "REJECTED", "policyViolation": "OFF_TOPIC"}))
    sync()
    row = stored()["r1"]
    expected = {
        "google_location_name": G1, "rating": 2, "text": HINDI, "reviewer_name": "asha rao", "avatar_initials": "AR",
        "review_date": "2 Jan 2026", "sentiment": "Not assessed", "sentiment_source": None,
        "google_created_at": datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone.utc),
        "google_updated_at": datetime(2026, 2, 3, 4, 5, 6, tzinfo=timezone.utc),
        "google_reply_text": "Thanks 🙏", "google_reply_updated_at": datetime(2026, 2, 4, tzinfo=timezone.utc),
        "google_reply_state": "REJECTED", "google_reply_violation": "OFF_TOPIC", "google_removed_at": None,
        # Nothing was published by us, and nobody decided anything yet.
        "google_posting_status": "NOT_CONNECTED", "google_posting_attempted_at": None,
        "user_action": "Pending", "action_status": "WAITING", "final_reply_text": None, "reply_status": "Waiting",
    }
    assert {k: row[k] for k in expected} == expected


def test_review_without_text_name_or_reply(api, linked, sync, at_google, stored):  # noqa: F811
    """Like the first real review that was read."""
    at_google.only(review("r1"))
    sync()
    row = stored()["r1"]
    assert (row["text"], row["reviewer_name"], row["avatar_initials"]) == ("", "Google user", "GU")
    assert [row[k] for k in row if k.startswith("google_reply_")] == [None] * 4
    shown = api("GET", "/reviews", linked).json()["items"]
    assert [(r["text"], r["rating"], r["reply_status"]) for r in shown] == [("", 5, "Waiting")]


def test_location_without_reviews(sync, at_google, stored, state):
    at_google.answers[""] = httpx.Response(200, json={})
    assert counts(sync()) == (0, 0, 0, 0, 0)
    assert stored() == {} and state()["synced_at"] is not None


def test_newest_reviews_are_listed_first(api, linked, sync, at_google):  # noqa: F811
    at_google.only(*(review(f"r{9 - i}", createTime=f"202{i}-01-01T00:00:00Z") for i in (5, 4, 6)))
    sync()
    assert [r["review_date"] for r in api("GET", "/reviews", linked).json()["items"]] == ["1 Jan 2026", "1 Jan 2025", "1 Jan 2024"]


def test_text_that_postgres_cannot_store(sync, at_google, stored):
    body = '{"totalReviewCount": 1, "reviews": [{"reviewId": "r1", "starRating": "FIVE", "comment": "a\\u0000b\\ud83d",' \
           '"createTime": "2026-01-01T00:00:00Z", "updateTime": "2026-01-01T00:00:00Z"}]}'
    at_google.answers[""] = httpx.Response(200, text=body)
    sync()
    assert stored()["r1"]["text"] == "ab?"


# --- Repeating ---------------------------------------------------------------------


def test_repeating_changes_nothing_but_the_confirmation(sync, stored, state):
    sync()
    before, first = stored(), state()
    assert counts(sync()) == (3, 0, 0, 3, 0)
    after = stored()
    assert state()["synced_at"] > first["synced_at"]
    for name, row in before.items():
        assert after[name]["google_synced_at"] > row["google_synced_at"]
        ignored = ("google_synced_at", "updated_at")
        assert {k: v for k, v in after[name].items() if k not in ignored} == \
               {k: v for k, v in row.items() if k not in ignored}


def test_new_imports_use_remaining_plan_allowance_and_updates_still_work(sync, at_google, stored, sql, api, linked):
    target = sql("SELECT business_id FROM google_location_links LIMIT 1")[0]
    review_limit = sql("SELECT reviews_limit FROM plans WHERE slug = 'starter'")[0]["reviews_limit"]
    sql(
        "INSERT INTO monthly_usage (business_id, month, reviews) "
        "VALUES (:business_id, date_trunc('month', now())::date, :used)",
        business_id=target["business_id"],
        used=review_limit - 1,
    )
    at_google.only(
        review("r1", comment="First", createTime="2026-03-01T00:00:00Z"),
        review("r2", comment="Second", createTime="2026-02-01T00:00:00Z"),
        review("r3", comment="Third", createTime="2026-01-01T00:00:00Z"),
    )

    result = sync()
    assert (result["created"], result["updated"], result["skipped"], result["skipped_reason"]) == (
        1, 0, 2, "REVIEW_LIMIT_REACHED",
    )
    assert set(stored()) == {"r1"}
    assert sql("SELECT reviews FROM monthly_usage")[0]["reviews"] == review_limit
    status = api("GET", "/google/status", linked).json()["links"][0]
    assert (status["reviews_sync_state"], status["reviews_sync_error"]) == ("partial", "REVIEW_LIMIT_REACHED")

    at_google.only(review("r1", comment="Updated"), review("r2"), review("r3"))
    result = sync()
    assert (result["created"], result["updated"], result["skipped"]) == (0, 1, 2)
    assert stored()["r1"]["text"] == "Updated"
    assert sql("SELECT reviews FROM monthly_usage")[0]["reviews"] == review_limit


def test_pilot_allows_only_the_configured_business_and_location(sync, sql, at_google, api, linked, monkeypatch):
    from app.core.config import settings

    target = sql("SELECT business_id, location_id FROM google_location_links LIMIT 1")[0]
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_ENABLED", False)
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_ENABLED", True)
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID", target["business_id"])
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID", target["location_id"])

    assert settings.google_review_sync_enabled_for(target["business_id"], target["location_id"])
    assert not settings.google_review_sync_enabled_for(target["business_id"], target["location_id"] + 1)
    assert sync()["created"] == 3
    status = api("GET", "/google/status", linked).json()
    assert status["review_sync_available"] is True
    assert status["links"][0]["review_sync_available"] is True
    refused = api("POST", f"/google/links/{target['location_id'] + 1}/sync-reviews", linked)
    assert (refused.status_code, refused.json()["code"]) == (503, "GOOGLE_SYNC_DISABLED")
    assert len(at_google.calls) == 3


def test_status_disables_locations_outside_the_plan(api, linked, sql, at_google):  # noqa: F811
    second_link = link(api, linked, G2).json()
    first_id = sql(
        "SELECT location_id FROM google_location_links WHERE location_id <> :second_id",
        second_id=second_link["location_id"],
    )[0]["location_id"]
    sql("UPDATE plans SET locations_limit = 2 WHERE slug = 'starter'")

    links = api("GET", "/google/status", linked).json()["links"]
    by_id = {item["location_id"]: item for item in links}
    assert by_id[first_id]["in_plan"] is True
    assert by_id[second_link["location_id"]]["in_plan"] is False
    assert by_id[second_link["location_id"]]["review_sync_available"] is False

    calls = len(at_google.calls)
    refused = api("POST", f"/google/links/{second_link['location_id']}/sync-reviews", linked)
    assert (refused.status_code, refused.json()["code"]) == (403, "LOCATION_NOT_IN_PLAN")
    assert len(at_google.calls) == calls


def test_retention_deletes_only_expired_google_reviews_and_cascades_alerts(sync, sql, client):
    sync()
    sql("UPDATE reviews SET google_synced_at = now() - interval '31 days' WHERE google_review_id IS NOT NULL")
    sql(
        "INSERT INTO whatsapp_review_alerts (created_at, updated_at, review_id, business_id, recipient_phone, "
        "alert_state, delivery_status, attempts) "
        "SELECT now(), now(), id, business_id, '+15550000000', 'OPEN', 'UNKNOWN', 0 "
        "FROM reviews WHERE google_review_id = 'r1'"
    )
    sql(
        "INSERT INTO reviews (created_at, updated_at, reviewer_name, avatar_initials, rating, text, review_date, "
        "sentiment, ai_draft, user_action, reply_status, action_status, google_posting_status, location_id, business_id) "
        "SELECT now(), now(), 'Manual', 'M', 5, 'manual', 'Today', 'Positive', '', 'Pending', 'Waiting', "
        "'WAITING', 'NOT_CONNECTED', location_id, business_id FROM google_location_links LIMIT 1"
    )

    assert client.portal.call(google_review_sync.expire_google_reviews) == 3
    assert sql("SELECT count(*) n FROM reviews WHERE google_review_id IS NOT NULL")[0]["n"] == 0
    assert sql("SELECT count(*) n FROM reviews WHERE google_review_id IS NULL")[0]["n"] == 1
    assert sql("SELECT * FROM whatsapp_review_alerts") == []


def test_polling_is_disabled_without_the_explicit_pilot(client, at_google, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_ENABLED", False)
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS", 0)
    assert client.portal.call(google_review_sync.poll_pilot_once) is None
    assert at_google.calls == []


def test_polling_uses_only_the_allowlisted_eligible_location(client, sql, linked, at_google, stored, monkeypatch):
    from app.core.config import settings

    target = sql("SELECT business_id, location_id FROM google_location_links LIMIT 1")[0]
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_ENABLED", False)
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_ENABLED", True)
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID", target["business_id"])
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID", target["location_id"])
    monkeypatch.setattr(settings, "GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS", 900)

    result = client.portal.call(google_review_sync.poll_pilot_once)
    assert result is not None and result.created == 3
    assert len(at_google.calls) == 3
    assert set(stored()) == {"r1", "r2", "r3"}


def test_changes_on_google_are_taken_over(sync, at_google, stored):
    at_google.only(review("r1", comment="Great", reviewReply={"comment": "Old"}), review("r2"))
    sync()
    ids = {k: v["id"] for k, v in stored().items()}
    at_google.only(review("r1", starRating="ONE", comment="Terrible", updateTime="2026-03-01T00:00:00Z"), review("r2"))
    assert counts(sync()) == (2, 0, 1, 1, 0)
    rows = stored()
    assert {k: v["id"] for k, v in rows.items()} == ids
    assert (rows["r1"]["rating"], rows["r1"]["text"], rows["r1"]["sentiment"]) == (1, "Terrible", "Not assessed")
    assert (rows["r1"]["google_reply_text"], rows["r1"]["reply_status"]) == (None, "Waiting")


@pytest.mark.parametrize("state_,status", [(None, "Posted"), ("APPROVED", "Posted"), ("PENDING", "Waiting"), ("REJECTED", "Waiting")])
def test_only_a_public_reply_counts_as_replied(sync, at_google, stored, state_, status):
    reply = {"comment": "Thanks", **({"reviewReplyState": state_} if state_ else {})}
    at_google.only(review("r1", reviewReply=reply))
    sync()
    assert (stored()["r1"]["reply_status"], stored()["r1"]["google_reply_state"]) == (status, state_)


def test_the_users_decision_and_draft_survive(api, linked, sync, at_google, stored, sql):  # noqa: F811
    at_google.only(review("r1", comment="Good"))
    sync()
    sql("UPDATE reviews SET ai_draft = 'my draft'")
    assert api("PUT", f"/reviews/{stored()['r1']['id']}/action", linked,
               json={"action": "EDIT", "reply_text": "my reply"}).status_code == 200
    at_google.only(review("r1", comment="Changed", reviewReply={"comment": "Written on Google"}))
    sync()
    row = stored()["r1"]
    assert (row["text"], row["google_reply_text"]) == ("Changed", "Written on Google")
    assert (row["user_action"], row["action_status"], row["reply_status"], row["final_reply_text"], row["ai_draft"]) == \
        ("EDIT", "EDITED", "Edited", "my reply", "my reply")


def test_absent_reviews_are_kept_but_not_confirmed(sync, at_google, stored):
    sync()
    before = stored()
    at_google.only(review("r1"))
    assert counts(sync()) == (1, 0, 0, 1, 2)
    after = stored()
    assert (after["r2"], after["r3"]) == (before["r2"], before["r3"])


def test_review_listed_twice_is_stored_once_in_its_newest_version(sync, at_google, stored):
    new = review("r1", comment="new", updateTime="2026-05-01T00:00:00Z")
    at_google.pages = {"": ([new], "p2"), "p2": ([review("r1", comment="old"), review("r2")], "")}
    at_google.total = 2
    assert counts(sync()) == (2, 2, 0, 0, 0)
    assert stored()["r1"]["text"] == "new"


def test_reviews_follow_the_profile_to_another_location(api, linked, sync, at_google, stored, sql):  # noqa: F811
    sync()
    old = stored()["r1"]["location_id"]
    assert api("DELETE", f"/google/links/{old}", linked).status_code == 204
    new = link(api, linked).json()["location_id"]
    assert new != old
    assert counts(sync(location_id=new)) == (3, 0, 0, 3, 0)
    assert {r["location_id"] for r in stored().values()} == {new}


def test_manual_reviews_are_left_alone(sync, sql):
    sql("""INSERT INTO reviews (created_at, updated_at, reviewer_name, avatar_initials, rating, text, review_date, sentiment,
           ai_draft, user_action, reply_status, action_status, google_posting_status, location_id, business_id)
           SELECT now(), now(), 'Manual', 'M', 1, 't', 'x', 'Negative', 'd', 'Pending', 'Waiting', 'WAITING', 'NOT_CONNECTED',
           location_id, business_id FROM google_location_links""")
    before = dict(sql("SELECT * FROM reviews")[0])
    assert counts(sync()) == (3, 3, 0, 0, 0)
    assert dict(sql("SELECT * FROM reviews WHERE google_review_id IS NULL")[0]) == before


# --- Failure: nothing is stored and success is never claimed ----------------------------


BAD_PAGES = {
    "unreadable rating": (httpx.Response(200, json={"totalReviewCount": 3, "reviews": [review("r2", starRating="SIX")]}), "GOOGLE_INCOMPLETE"),
    "unspecified rating": (httpx.Response(200, json={"totalReviewCount": 3, "reviews": [
        review("r2", starRating="STAR_RATING_UNSPECIFIED")]}), "GOOGLE_INCOMPLETE"),
    "no dates": (httpx.Response(200, json={"totalReviewCount": 3, "reviews": [{"reviewId": "r2", "starRating": "ONE"}]}), "GOOGLE_INCOMPLETE"),
    "ends early": (httpx.Response(200, json={"totalReviewCount": 3}), "GOOGLE_INCOMPLETE"),
    "not JSON": (httpx.Response(200, text="<html>"), "GOOGLE_UNAVAILABLE"),
    "bad page token": (httpx.Response(200, json={"reviews": [], "nextPageToken": 7}), "GOOGLE_UNAVAILABLE"),
    "repeated token": (httpx.Response(200, json={"reviews": [], "nextPageToken": "p2"}), "GOOGLE_UNAVAILABLE"),
    "server error": (api_error(503), "GOOGLE_UNAVAILABLE"),
    "timeout": (httpx.ReadTimeout("x"), "GOOGLE_TIMEOUT"),
    "rate limit": (api_error(429), "GOOGLE_RATE_LIMITED"),
    "not approved": (api_error(403, "SERVICE_DISABLED"), "GOOGLE_API_NOT_APPROVED"),
    "no permission": (api_error(403), "GOOGLE_PERMISSION_DENIED"),
    "not found": (api_error(404), "GOOGLE_NOT_FOUND"),
    "bad request": (api_error(400), "GOOGLE_REQUEST_REJECTED"),
}


@pytest.mark.parametrize("answer,code", BAD_PAGES.values(), ids=BAD_PAGES.keys())
@pytest.mark.parametrize("synced_before", [False, True])
def test_failure_after_the_first_page(api, linked, sync, at_google, stored, state, answer, code, synced_before):  # noqa: F811
    if synced_before:
        sync()
    rows, before = stored(), state()
    at_google.pages[""] = ([review("r1", comment="changed"), review("new")], "p2")
    at_google.answers["p2"] = answer
    response = api("POST", f"/google/links/{own_locations(api, linked)[-1]['id']}/sync-reviews", linked)
    assert (response.status_code >= 400, response.json()["code"]) == (True, code)
    assert stored() == rows
    after = state()
    assert (after["sync_error"], after["synced_at"]) == (code, before["synced_at"])
    assert after["sync_finished_at"] > after["sync_started_at"]
    # And it recovers.
    del at_google.answers["p2"]
    sync()
    assert state()["sync_error"] is None and "new" in stored()


def test_unreadable_review_fails_even_if_the_total_fits(sync, at_google, stored, state):
    at_google.only(review("r1"), review("r2", starRating="SIX"))
    at_google.total = 1
    assert sync(502)["code"] == state()["sync_error"] == "GOOGLE_INCOMPLETE"
    assert stored() == {} and state()["synced_at"] is None


def test_reviews_without_a_total_cannot_be_verified(sync, at_google, stored):
    at_google.total = "absent"
    assert sync(502)["code"] == "GOOGLE_INCOMPLETE"
    assert stored() == {}


def test_review_added_while_reading_is_not_a_failure(sync, at_google, stored):
    at_google.pages = {"": ([review("r1")], "p2"), "p2": ([review("r2")], "")}
    at_google.answers["p2"] = httpx.Response(200, json={"totalReviewCount": 3, "reviews": [review("r2")]})
    assert counts(sync()) == (2, 2, 0, 0, 0)


def page_of(*reviews, total, token=""):
    return httpx.Response(200, json={"reviews": list(reviews), "totalReviewCount": total, "nextPageToken": token})


def test_reviews_missing_from_a_later_page_are_read_again(sync, at_google, stored):
    """Google: "some reviews may be missing from page 2 onwards" (known issue of 2026-06-17)."""
    at_google.pages = {"": ([review("r1")], "p2"), "p2": ([review("r2"), review("r3")], "")}
    at_google.once["p2"] = [page_of(review("r3"), total=3)]
    assert counts(sync()) == (3, 3, 0, 0, 0)
    assert set(stored()) == {"r1", "r2", "r3"} and len(at_google.calls) == 4


def test_review_removed_while_reading_does_not_hide_another(sync, at_google, stored):
    """r1 is removed after page 1 was read, so r3 moves up to page 1 and page 2 is empty. Two
    reviews were read and two exist, but they are not the same two."""
    at_google.pages = {"": ([review("r2"), review("r3")], ""), "p2": ([], "")}
    at_google.once[""] = [page_of(review("r1"), review("r2"), total=3, token="p2")]
    at_google.once["p2"] = [page_of(total=2)]
    assert sync()["total"] == 2
    assert set(stored()) == {"r2", "r3"}


def test_listing_that_never_settles_stores_nothing(sync, at_google, stored, state):
    at_google.answers[""] = page_of(review("r1"), review("r2"), total=3, token="p2")
    at_google.answers["p2"] = page_of(total=2)
    assert sync(502)["code"] == state()["sync_error"] == "GOOGLE_INCOMPLETE"
    assert stored() == {} and len(at_google.calls) == 2 * google_review_sync.LISTING_ATTEMPTS


def test_revoked_access(api, linked, sync, google, state, stored):  # noqa: F811
    google.access_tokens.clear()
    google.grant_valid = False
    assert sync(409)["code"] == "GOOGLE_RECONNECT_REQUIRED"
    assert (state()["sync_error"], state()["synced_at"], stored()) == ("GOOGLE_RECONNECT_REQUIRED", None, {})


def test_expired_token_is_refreshed(sync, sql):
    age_tokens(sql)
    assert sync()["total"] == 3


def test_database_failure_saves_nothing_and_leaks_nothing(sync, state, stored, monkeypatch, caplog):
    values = google_review_sync._google_values

    def broken(review_):
        return {**values(review_), "text": "private text", **({"rating": 9} if review_.review_id == "r3" else {})}

    monkeypatch.setattr(google_review_sync, "_google_values", broken)
    answer = sync(500)
    assert answer["code"] == state()["sync_error"] == "SYNC_FAILED"
    assert stored() == {} and state()["synced_at"] is None
    assert "private text" not in caplog.text + str(answer)


def test_listing_has_a_time_limit(sync, state, stored, monkeypatch):
    async def endless(link_):
        await asyncio.sleep(20)

    monkeypatch.setattr(google_review_sync, "_fetch", endless)
    monkeypatch.setattr(google_review_sync, "MAX_DURATION", 0.05)
    assert sync(504)["code"] == state()["sync_error"] == "GOOGLE_TIMEOUT"


def test_interrupted_synchronization_is_recorded(client, linked, sync, state, sql, monkeypatch):  # noqa: F811
    target = sql("SELECT business_id, location_id FROM google_location_links")[0]

    async def main():
        reading = asyncio.Event()

        async def endless(link_):
            reading.set()
            await asyncio.sleep(20)

        monkeypatch.setattr(google_review_sync, "_fetch", endless)
        task = asyncio.create_task(google_review_sync.sync_location(target["business_id"], target["location_id"], 500))
        await asyncio.wait_for(reading.wait(), 10)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    client.portal.call(main)
    assert (state()["sync_error"], state()["synced_at"]) == ("SYNC_INTERRUPTED", None)


# --- At the same time ---------------------------------------------------------------------


@pytest.fixture
def while_reading(monkeypatch):
    """Run an async function(link) after Google's answers were read, before they are stored."""
    def use(action):
        fetch = google_review_sync._fetch

        async def run(link_):
            reviews = await fetch(link_)
            monkeypatch.setattr(google_review_sync, "_fetch", fetch)
            await action(link_)
            return reviews
        monkeypatch.setattr(google_review_sync, "_fetch", run)
    return use


async def execute(statement):
    from sqlalchemy import text
    from app.core.database import engine
    async with engine.begin() as connection:
        await connection.execute(text(statement))


def test_only_one_at_a_time(sync, while_reading, state):
    seen = []

    async def second(link_):
        with pytest.raises(GoogleError) as caught:
            await google_review_sync.sync_location(link_.business_id, link_.location_id, 500)
        seen.append(caught.value.code)

    while_reading(second)
    assert sync()["created"] == 3
    assert seen == ["SYNC_ALREADY_RUNNING"] and state()["sync_error"] is None


def test_abandoned_synchronization_can_be_repeated(sync, sql, state):
    def running_for(age):
        sql("UPDATE google_location_links SET reviews_sync_started_at = :t, reviews_sync_finished_at = NULL",
            t=datetime.now(timezone.utc) - age)

    running_for(google_review_sync.ABANDONED_AFTER - timedelta(minutes=1))
    assert sync(409)["code"] == "SYNC_ALREADY_RUNNING"
    assert state()["sync_finished_at"] is None
    running_for(google_review_sync.ABANDONED_AFTER + timedelta(minutes=1))
    sync()


def test_the_one_that_was_taken_over_stores_nothing(sync, while_reading, stored, state):
    async def take_over(link_):
        await execute("UPDATE google_location_links SET reviews_sync_started_at = reviews_sync_started_at + interval '1 second'")

    while_reading(take_over)
    assert sync(409)["code"] == "GOOGLE_LINK_CHANGED"
    # The newer one is still running: neither finished nor failed.
    assert stored() == {} and (state()["sync_finished_at"], state()["sync_error"]) == (None, None)


def test_unlinked_while_reading(sync, while_reading, stored):
    async def unlink(link_):
        await execute("DELETE FROM google_location_links")

    while_reading(unlink)
    assert sync(409)["code"] == "GOOGLE_LINK_CHANGED"
    assert stored() == {}


async def someone_is_blocked():
    """Wait until a statement in this database waits for a lock."""
    from sqlalchemy import text
    from app.core.database import engine
    async with asyncio.timeout(10):
        while True:
            async with engine.begin() as connection:
                if (await connection.execute(text(
                        "SELECT 1 FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
                ))).first():
                    return
            await asyncio.sleep(0.02)


def test_location_deleted_while_storing_is_no_deadlock(client, linked, sync, stored, sql):  # noqa: F811
    from sqlalchemy import text
    from app.core.database import engine
    target = sql("SELECT business_id b, location_id l FROM google_location_links")[0]

    async def main():
        async with engine.connect() as deleting:
            await deleting.execute(text("SELECT 1 FROM locations WHERE id = :l FOR UPDATE"), {"l": target["l"]})
            task = asyncio.create_task(google_review_sync.sync_location(target["b"], target["l"], 500))
            await someone_is_blocked()
            await deleting.execute(text("DELETE FROM locations WHERE id = :l"), {"l": target["l"]})
            await deleting.commit()
            with pytest.raises(GoogleError) as caught:
                await task
            assert caught.value.code == "GOOGLE_LINK_CHANGED"

    client.portal.call(main)
    assert stored() == {} and sql("SELECT 1 FROM google_location_links") == []


def test_deleting_a_location_locks_it_before_its_reviews(client, api, linked, sync, sql):  # noqa: F811
    """The same order as storing: otherwise each could wait for the other."""
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy import text
    from app.core.database import engine
    sync()
    location_id = sql("SELECT location_id l FROM google_location_links")[0]["l"]

    async def begin():
        connection = await engine.connect()
        await connection.execute(text("SELECT 1 FROM locations FOR KEY SHARE"))
        return connection

    async def reviews_are_free(connection):
        await someone_is_blocked()
        try:
            return len((await connection.execute(text("SELECT id FROM reviews FOR UPDATE NOWAIT"))).all())
        finally:
            await connection.rollback()
            await connection.close()

    storing = client.portal.call(begin)
    with ThreadPoolExecutor(1) as pool:
        deletion = pool.submit(api, "DELETE", f"/locations/{location_id}", linked)
        assert client.portal.call(reviews_are_free, storing) == 3
        assert deletion.result(20).status_code == 204
    assert sql("SELECT 1 FROM reviews") == []


def test_reviews_are_locked_in_the_order_of_their_ids(client, sync, at_google, sql):
    """Like bulk actions, which update by id: otherwise each could wait for the other."""
    from sqlalchemy import text
    from app.core.database import engine
    # The oldest gets the lowest id, so that Google's ids are in the opposite order.
    at_google.only(*(review(f"r{4 - i}", createTime=f"202{i}-01-01T00:00:00Z") for i in (1, 2, 3)))
    sync()
    target = sql("SELECT business_id b, location_id l FROM google_location_links")[0]
    ids = sorted(r["id"] for r in sql("SELECT id FROM reviews"))
    # Last in the table and in the index by date, so that only sorting puts it first.
    sql("UPDATE reviews SET google_created_at = now() WHERE id = :i", i=ids[0])

    async def main():
        async with engine.connect() as acting:
            await acting.execute(text("SELECT 1 FROM reviews WHERE id = :i FOR UPDATE"), {"i": ids[0]})
            task = asyncio.create_task(google_review_sync.sync_location(target["b"], target["l"], 500))
            await someone_is_blocked()
            await acting.execute(text("SELECT 1 FROM reviews WHERE id = :i FOR UPDATE NOWAIT"), {"i": ids[-1]})
            await acting.commit()
            return await task

    assert client.portal.call(main).total == 3


def test_decision_made_while_reading_survives(sync, while_reading, stored, at_google):
    sync()
    at_google.only(review("r1", reviewReply={"comment": "Written on Google"}), review("r2"), review("r3"))

    async def approve(link_):
        await execute("UPDATE reviews SET user_action = 'YES', reply_status = 'Approved', action_status = 'APPROVED', "
                      "final_reply_text = 'mine' WHERE google_review_id = 'r1'")

    while_reading(approve)
    sync()
    row = stored()["r1"]
    assert (row["user_action"], row["reply_status"], row["final_reply_text"], row["google_reply_text"]) == \
        ("YES", "Approved", "mine", "Written on Google")


# --- Who may do what ------------------------------------------------------------------------


def test_login_is_required(api):
    assert api("POST", "/google/links/1/sync-reviews").status_code == 401


def test_other_businesses_cannot_synchronize_it(sync, at_google, make_user, state, stored):
    other = make_user("other@example.com")
    foreign = sync(404, token=other)
    assert foreign == sync(404, token=other, location_id=99999)
    assert foreign["code"] == "GOOGLE_LOCATION_NOT_LINKED"
    assert at_google.calls == [] and stored() == {} and state()["sync_started_at"] is None


def test_location_that_is_not_linked(api, linked, sync, at_google):  # noqa: F811
    unlinked = own_locations(api, linked)[0]["id"]
    assert sync(404, location_id=unlinked)["code"] == "GOOGLE_LOCATION_NOT_LINKED"
    assert at_google.calls == []


def test_only_the_requested_location_is_read(api, linked, sync, at_google, sql):  # noqa: F811
    assert link(api, linked, G2).status_code == 201
    sync()
    assert {call[1] for call in at_google.calls} == {f"/v4/{ACCOUNT}/{G1}/reviews"}
    other = sql("SELECT * FROM google_location_links WHERE google_location_name = :g", g=G2)[0]
    assert other["reviews_sync_started_at"] is other["reviews_synced_at"] is None


def test_two_businesses_keep_their_own_copies(api, sync, connect, make_user, sql):  # noqa: F811
    sync()
    other = make_user("other@example.com")
    connect(other)
    location_id = link(api, other).json()["location_id"]
    sql("UPDATE google_location_links SET created_at = '2000-01-01'")
    assert sync(token=other, location_id=location_id)["created"] == 3
    assert [r["n"] for r in sql("SELECT count(*) n FROM reviews GROUP BY business_id")] == [3, 3]


def test_requests_are_limited(sync):
    for _ in range(10):
        sync()
    sync(429)


def test_no_ai_message_or_reply(sync, at_google, google, twilio, emails, stored, sql, monkeypatch):  # noqa: F811
    from app.core import ai, gemini_client, whatsapp
    used = []
    for module, name in ((ai, "generate_ai_reply"), (ai, "analyze_review_sentiment"), (whatsapp, "send_whatsapp_alert"),
                         (gemini_client, "analyze_sentiment"), (gemini_client, "generate_reply")):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, lambda *a, _name=name, **k: used.append(_name))
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    twilio.messages.clear()
    at_google.only(review("bad", starRating="ONE", comment="Awful"), review("good", comment="Lovely"))
    sync()
    assert used == twilio.messages == emails == []
    assert sql("SELECT 1 FROM whatsapp_review_alerts") == []
    assert {method for method, *_ in at_google.calls} == {"GET"}
    for row in stored().values():
        assert (row["ai_draft"], row["ai_generated_at"], row["user_action"], row["final_reply_text"]) == ("", None, "Pending", None)

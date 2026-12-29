"""The inbox page by page, and reviews that customers add, change and delete themselves."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from tests.test_google import connect, google, start, user  # noqa: F401
from tests.test_google_review_sync import at_google, stored, sync  # noqa: F401
from tests.test_google_reviews import linked, review  # noqa: F401
from tests.test_review_analytics import ago, at, imported, replied  # noqa: F401


@pytest.fixture
def owner(make_user):
    return make_user()


@pytest.fixture
def body(api):
    def run(token, **changes):
        return {"location_id": api("GET", "/locations", token).json()[0]["id"], "reviewer_name": "Asha Rao", "rating": 5,
                "text": "Good", "review_date": "2024-02-03", "source": "phone", "not_from_google": True, **changes}
    return run


@pytest.fixture
def add(api, body):
    def run(token, status=201, **changes):
        response = api("POST", "/reviews", token, json=body(token, **changes))
        assert response.status_code == status, response.text
        return response.json()
    return run


# --- The inbox --------------------------------------------------------------------------------


def test_pages_cover_every_review_once(api, owner, add):
    ids = [add(owner, rating=1 + i % 5)["id"] for i in range(7)]
    pages = [api("GET", "/reviews", owner, params={"page": n, "page_size": 3}).json() for n in (1, 2, 3, 4)]
    assert [r["id"] for p in pages for r in p["items"]] == ids[::-1]
    assert [(len(p["items"]), p["has_next"], p["total"]) for p in pages] == [(3, True, 7), (3, True, 7), (1, False, 7), (0, False, 7)]
    exact = api("GET", "/reviews", owner, params={"page_size": 7}).json()
    assert (len(exact["items"]), exact["has_next"]) == (7, False)
    for bad in ({"page": 0}, {"page": 10**9}, {"page_size": 0}, {"page_size": 101}, {"rating": 6}, {"source": "x"}):
        assert api("GET", "/reviews", owner, params=bad).status_code == 422, bad


def test_filters(api, owner, add):
    add(owner, reviewer_name="Percent", rating=2, text="100% fine_day")
    add(owner, reviewer_name="Other", rating=4, text="100 fine day")
    names = lambda **params: [r["reviewer_name"] for r in api("GET", "/reviews", owner, params=params).json()["items"]]  # noqa: E731
    assert names(rating=2) == ["Percent"] and names(rating=1) == []
    assert names(search="0%") == names(search="E_D") == ["Percent"]  # % and _ are ordinary characters
    assert names(search="\x00") == names() == ["Other", "Percent"]
    assert names(source="manual") == ["Other", "Percent"] and names(source="google") == []


def test_no_total_as_soon_as_google_reviews_are_listed(api, linked, imported, add):  # noqa: F811
    imported(at(ago(days=1), starRating="ONE"), at(ago(days=2), "r2", starRating="FIVE"))
    add(linked)
    page = lambda **params: api("GET", "/reviews", linked, params=params).json()  # noqa: E731
    assert (len(page()["items"]), page()["total"], page(page_size=1)["has_next"]) == (3, None, True)
    assert (page(source="google")["total"], page(source="manual")["total"], page(rating=3)["total"]) == (None, 1, 0)


def test_one_review(api, linked, imported, stored):  # noqa: F811
    imported(at(ago(days=1), reviewReply=replied(ago(hours=1), "PENDING")))
    shown = api("GET", f"/reviews/{stored()['r1']['id']}", linked).json()
    assert (shown["from_google"], shown["manual_source"], shown["reply_stage"]) == (True, None, "UNCONFIRMED")
    assert shown["google_synced_at"] and shown["added_at"]
    assert api("GET", "/reviews/999999", linked).status_code == 404


# --- Adding -------------------------------------------------------------------------------------


def test_a_manual_review_says_where_it_is_from(api, owner, add):
    created = add(owner, reviewer_name="  asha rao ")
    assert (created["reviewer_name"], created["avatar_initials"], created["review_date"]) == ("asha rao", "AR", "3 Feb 2024")
    assert (created["from_google"], created["manual_source"], created["manual_date"]) == (False, "phone", "2024-02-03")
    assert (created["reply_stage"], created["google_posting_status"]) == ("WAITING", "NOT_CONNECTED")
    today = datetime.now(timezone.utc).date()
    assert add(owner, review_date=None)["review_date"] == f"{today.day} {today:%b %Y}"
    assert api("GET", f"/reviews/{created['id']}", owner).json() == created


@pytest.mark.parametrize("changes", [
    {"reviewer_name": " A "}, {"reviewer_name": "x" * 256}, {"rating": 0}, {"rating": 6}, {"rating": None}, {"text": "x" * 5001},
    {"text": "a\x00b"}, {"reviewer_name": "a\x00b"}, {"review_date": "yesterday"}, {"review_date": "1999-12-31"},
    {"review_date": (date.today() + timedelta(days=3)).isoformat()}, {"source": "google"}, {"source": None},
    {"not_from_google": False}, {"not_from_google": None}, {"request_id": "x"}, {"location_id": 2**31},
])
def test_invalid_reviews_are_refused(api, owner, body, sql, changes):
    assert api("POST", "/reviews", owner, json=body(owner, **changes)).status_code == 422
    assert sql("SELECT 1 FROM reviews") == []


@pytest.mark.parametrize("text", [
    "(Translated by Google) Very good", "see https://maps.app.goo.gl/abc", "https://www.google.co.in/maps/place/x", "https://g.page/r/x/review",
])
def test_copies_from_google_are_refused(api, owner, body, add, sql, text):
    saved = add(owner)
    for method, path in (("POST", "/reviews"), ("PUT", f"/reviews/{saved['id']}")):
        response = api(method, path, owner, json=body(owner, text=text))
        assert (response.status_code, response.json()["code"]) == (422, "GOOGLE_CONTENT_NOT_ALLOWED")
    assert [r["text"] for r in sql("SELECT text FROM reviews")] == ["Good"]


def test_the_customer_may_mention_google(owner, add):
    add(owner, text="I found you on Google and google maps showed the way")


def test_a_client_cannot_claim_google_or_a_publication(api, owner, add, sql):
    add(owner, google_review_id="g1", google_location_name="locations/1", google_posting_status="POSTED", reply_status="Posted",
        business_id=999, user_action="YES", final_reply_text="Mine")
    [row] = sql("SELECT * FROM reviews")
    assert (row["google_review_id"], row["google_posting_status"], row["user_action"], row["final_reply_text"]) == (
        None, "NOT_CONNECTED", "Pending", None)


def test_a_repeated_request_saves_and_alerts_once(api, owner, add, sql, twilio, opt_in):
    opt_in()
    sent, request = len(twilio.messages), str(uuid4())
    with ThreadPoolExecutor(4) as pool:
        saved = list(pool.map(lambda _: add(owner, rating=1, request_id=request), range(4)))
    assert len({r["id"] for r in saved}) == 1 and len(sql("SELECT 1 FROM reviews")) == 1
    assert len(twilio.messages) == sent + 1
    assert sql("SELECT reviews FROM monthly_usage")[0]["reviews"] == 1
    # Another text with the same id must not look saved.
    assert add(owner, 409, rating=1, request_id=request, text="Changed")["code"] == "REVIEW_ALREADY_SAVED"


def test_the_same_request_id_of_another_business_is_not_related(owner, make_user, add):
    request = str(uuid4())
    assert add(owner, request_id=request)["id"] != add(make_user("b@example.com"), request_id=request)["id"]


def test_the_monthly_limit_holds_for_parallel_requests(api, owner, body, sql):
    sql("UPDATE plans SET reviews_limit = 2 WHERE slug = 'starter'")
    data = body(owner)
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda _: api("POST", "/reviews", owner, json=data).status_code, range(5)))
    assert sorted(codes) == [201, 201, 403, 403, 403] and len(sql("SELECT 1 FROM reviews")) == 2


def test_a_failed_alert_leaves_the_review_and_no_open_conversation(owner, add, sql, twilio, opt_in):
    opt_in()
    twilio.fail = True
    add(owner, rating=1)
    assert len(sql("SELECT 1 FROM reviews")) == 1
    [alert] = sql("SELECT alert_state, delivery_status, error_code FROM whatsapp_review_alerts")
    assert tuple(alert.values()) == ("EXPIRED", "FAILED", "20003")


# --- Changing and deleting ------------------------------------------------------------------------


def test_a_change_keeps_the_decision_and_renews_the_sentiment(api, owner, body, add):
    saved = add(owner)
    api("PUT", f"/reviews/{saved['id']}/action", owner, json={"action": "EDIT", "reply_text": "Thank you"})
    changed = api("PUT", f"/reviews/{saved['id']}", owner, json=body(
        owner, reviewer_name="Bela", rating=1, text="Bad", source="email", review_date=None))
    assert changed.status_code == 200, changed.text
    row = api("GET", f"/reviews/{saved['id']}", owner).json()
    assert row == changed.json()
    assert (row["reviewer_name"], row["avatar_initials"], row["rating"], row["text"], row["manual_source"], row["manual_date"]) == (
        "Bela", "B", 1, "Bad", "email", None)
    assert (row["sentiment"], row["sentiment_source"]) == ("Negative", "rating")
    assert (row["reply_stage"], row["final_reply_text"]) == ("EDITED", "Thank you")


def test_moving_to_another_location(api, owner, body, add, make_user, sql):
    saved, stranger = add(owner), make_user("b@example.com")
    second = api("POST", "/locations", owner, json={"name": "Second", "address": "Road 1", "city": "Pune"}).json()["id"]
    foreign = api("GET", "/locations", stranger).json()[0]["id"]
    path = f"/reviews/{saved['id']}"
    assert api("PUT", path, owner, json=body(owner, location_id=second)).json()["location_name"] == "Second"
    assert api("PUT", path, owner, json=body(owner, location_id=foreign)).status_code == 404
    assert sql("SELECT location_id l FROM reviews") == [{"l": second}]


def test_google_reviews_cannot_be_changed_or_deleted(api, linked, imported, stored, body):  # noqa: F811
    imported(at(ago(days=1)))
    before = stored()["r1"]
    for method, data in (("PUT", body(linked)), ("DELETE", None)):
        response = api(method, f"/reviews/{before['id']}", linked, json=data)
        assert (response.status_code, response.json()["code"]) == (403, "GOOGLE_REVIEW_READ_ONLY")
    assert stored()["r1"] == before


def test_the_database_keeps_manual_and_google_apart(linked, imported, sql):  # noqa: F811
    from sqlalchemy.exc import IntegrityError
    imported(at(ago(days=1)))
    for change in ("manual_source = 'phone'", "manual_date = now()", "manual_request_id = 'x'", "manual_source = 'google'"):
        with pytest.raises(IntegrityError):
            sql(f"UPDATE reviews SET {change}")


def test_deleting(api, owner, add, sql):
    saved = add(owner, rating=1)  # with an alert
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(lambda _: api("DELETE", f"/reviews/{saved['id']}", owner).status_code, range(2)))
    assert sorted(codes) == [204, 404]
    assert sql("SELECT 1 FROM reviews") == sql("SELECT 1 FROM whatsapp_review_alerts") == []
    # Otherwise the monthly allowance would have no end.
    assert sql("SELECT reviews FROM monthly_usage")[0]["reviews"] == 1


def test_without_a_plan_reviews_can_be_read_and_deleted_only(api, owner, body, add, sql):
    saved = add(owner)
    data = body(owner)
    sql("UPDATE users SET trial_ends_at = now() - interval '1 day'")
    assert api("PUT", f"/reviews/{saved['id']}", owner, json=data).status_code == 402
    assert api("POST", "/reviews", owner, json=data).status_code == 402
    assert api("GET", f"/reviews/{saved['id']}", owner).status_code == 200
    assert api("DELETE", f"/reviews/{saved['id']}", owner).status_code == 204


@pytest.mark.parametrize("method,path", [("GET", "/reviews"), ("POST", "/reviews"), ("GET", "/reviews/1"), ("PUT", "/reviews/1"), ("DELETE", "/reviews/1")])
def test_a_session_is_needed(api, method, path):
    assert api(method, path, json={}).status_code == 401


def test_changes_are_limited(api, owner, body, add, sql):
    saved, data = add(owner), body(owner)
    api("PUT", f"/reviews/{saved['id']}", owner, json=data)
    assert sql("UPDATE rate_limit_counters SET count = 120 WHERE count = 2") == 1
    for method in ("PUT", "DELETE"):
        assert api(method, f"/reviews/{saved['id']}", owner, json=data).status_code == 429
    assert api("POST", "/reviews", owner, json=data).status_code == 429


def test_a_review_deleted_while_the_ai_writes(api, owner, add, sql, client, monkeypatch):
    from sqlalchemy import text
    from app.core.database import engine
    from app.routers import reviews
    saved = add(owner)

    async def slow(**kwargs):
        async with engine.begin() as connection:
            await connection.execute(text("DELETE FROM reviews"))
        return {"reply": "Late", "status": "generated"}
    monkeypatch.setattr(reviews, "generate_ai_reply", slow)
    assert api("POST", f"/reviews/{saved['id']}/regenerate-ai", owner).status_code == 404


# --- Google status --------------------------------------------------------------------------------


def test_status_shows_the_last_synchronization(api, linked, imported, sql, monkeypatch):  # noqa: F811
    status = lambda: api("GET", "/google/status", linked).json()  # noqa: E731
    [link] = status()["links"]
    assert (link["reviews_sync_state"], link["reviews_synced_at"], status()["review_sync_available"]) == ("never", None, True)
    imported(at(ago(days=1)))
    synced = status()["links"][0]
    assert synced["reviews_sync_state"] == "succeeded" and synced["reviews_synced_at"]
    # A later failure does not hide when it last worked.
    sql("UPDATE google_location_links SET reviews_sync_error = 'GOOGLE_TIMEOUT'")
    assert status()["links"][0] == {
        **synced,
        "reviews_sync_state": "failed",
        "reviews_sync_error": "GOOGLE_TIMEOUT",
    }
    sql("UPDATE google_location_links SET reviews_sync_error = NULL, reviews_sync_finished_at = NULL, reviews_sync_started_at = now()")
    assert status()["links"][0]["reviews_sync_state"] == "running"
    sql("UPDATE google_location_links SET reviews_sync_started_at = now() - interval '1 hour'")
    assert status()["links"][0]["reviews_sync_state"] == "failed"
    monkeypatch.setattr("app.core.config.settings.GOOGLE_REVIEW_SYNC_ENABLED", False)
    assert status()["review_sync_available"] is False


def test_manual_review_migration_keeps_reviews():
    """On a database of its own: up, down and up again."""
    import asyncio
    from tests.conftest import _admin_sql
    from tests.test_billing_migration import Database, migrate
    database = Database()
    asyncio.run(_admin_sql(f'CREATE DATABASE "{database.name}"'))
    try:
        migrate(database.url, "upgrade", "c4e8b1f6d3a7")
        database("INSERT INTO users (id, created_at, updated_at, full_name, email, hashed_password, role, is_active, is_verified, session_key) "
                 "VALUES (1, now(), now(), 'U', 'u@example.com', 'x', 'USER', true, true, 'k')",
                 "INSERT INTO businesses (id, created_at, updated_at, name, category, user_id) VALUES (1, now(), now(), 'B', 'C', 1)",
                 "INSERT INTO locations (id, created_at, updated_at, name, address, city, country, rating, total_reviews, pending_replies, "
                 "negative_reviews, auto_reply_mode, status, business_id) VALUES (1, now(), now(), 'L', '', '', '', 5, 0, 0, 0, 'Safe', 'x', 1)",
                 "INSERT INTO reviews (created_at, updated_at, reviewer_name, avatar_initials, rating, text, review_date, sentiment, ai_draft, "
                 "user_action, reply_status, action_status, google_posting_status, location_id, business_id) VALUES "
                 "(now(), now(), 'A', 'A', 5, 'x', '3 Feb 2024', 'Positive', '', 'Pending', 'Waiting', 'WAITING', 'NOT_CONNECTED', 1, 1)")
        before, schema = database.rows(), database.schema()
        migrate(database.url, "upgrade", "e5a9c2d7f1b4")
        [row] = database.rows()["reviews"]
        assert {**before["reviews"][0], "manual_source": None, "manual_date": None, "manual_request_id": None} == row
        migrate(database.url, "downgrade", "c4e8b1f6d3a7")
        assert (database.rows(), database.schema()) == (before, schema)
        migrate(database.url, "upgrade", "head")
        migrate(database.url, "check")
    finally:
        asyncio.run(_admin_sql(f'DROP DATABASE IF EXISTS "{database.name}" WITH (FORCE)'))

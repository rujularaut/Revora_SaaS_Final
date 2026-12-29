"""Input that used to end in a 500 or was stored although it is not valid."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.test_manual_reviews import add, body, owner  # noqa: F401

LIMIT = 4096  # Bytes of a reply on Google


@pytest.fixture
def location(api, owner):  # noqa: F811
    return api("GET", "/locations", owner).json()[0]


@pytest.fixture
def reply(api, owner):  # noqa: F811
    def run(review_id, text=None, action="EDIT"):
        return api("PUT", f"/reviews/{review_id}/action", owner, json={"action": action, "reply_text": text})
    return run


# --- NUL characters ---------------------------------------------------------------------------------


@pytest.fixture
def send(client, owner):  # noqa: F811
    """httpx refuses to encode half of an emoji itself; JSON can carry it escaped."""
    return lambda method, path, data: client.request(
        method, f"/api/v1{path}", content=json.dumps(data),
        headers={"Authorization": f"Bearer {owner}", "Content-Type": "application/json"})


@pytest.mark.parametrize("bad", ["ab\x00cdef", "half an emoji \ud83d"])
@pytest.mark.parametrize("field", ["subject", "category", "description", "priority"])
def test_tickets_that_cannot_be_stored_are_refused(send, api, owner, sql, field, bad):  # noqa: F811
    ticket = {"subject": "Help me", "category": "Billing", "description": "Please help", "priority": "Normal"}
    response = send("POST", "/support/tickets", {**ticket, field: bad})
    assert response.status_code == 422 and response.json()["fields"][0]["loc"][-1] == field
    assert sql("SELECT 1 FROM support_tickets") == []
    assert api("POST", "/support/tickets", owner, json=ticket).status_code == 201


@pytest.mark.parametrize("text", ["a\x00b", "\x00", "half an emoji \ud83d"])
def test_replies_that_cannot_be_stored_are_refused(send, owner, add, sql, text):  # noqa: F811
    review = add(owner)
    response = send("PUT", f"/reviews/{review['id']}/action", {"action": "EDIT", "reply_text": text})
    assert response.status_code == 422
    [row] = sql("SELECT action_status, final_reply_text FROM reviews")
    assert (row["action_status"], row["final_reply_text"]) == ("WAITING", None)


# --- Analytics --------------------------------------------------------------------------------------


@pytest.mark.parametrize("days,status", [
    (-1, 422), (0, 200), (7, 200), (30, 200), (90, 200), (365, 200), (3650, 200), (3651, 422), (10**12, 422), (10**30, 422),
    ("x", 422),
])
def test_days_are_bounded(api, owner, days, status):  # noqa: F811
    assert api("GET", f"/analytics/overview?days={days}", owner).status_code == status


# --- Plans ------------------------------------------------------------------------------------------

PLAN = {"name": "Team", "slug": "team", "price_inr": 100, "price_usd": 2, "features": ["a", "b"]}


@pytest.fixture
def admin(owner, sql):  # noqa: F811
    sql("UPDATE users SET role = 'ADMIN'")
    return owner


def test_a_plan_is_created_with_all_its_values(api, admin):
    response = api("POST", "/admin/plans", admin, json=PLAN)
    assert response.status_code == 200
    created = response.json()
    assert created["id"] and {**created, **PLAN} == created
    assert (created["locations_limit"], created["reviews_limit"], created["is_active"]) == (1, 500, True)
    assert created in api("GET", "/admin/plans", admin).json()


def test_a_used_slug_is_a_conflict(api, admin, sql):
    before = sql("SELECT * FROM plans ORDER BY id")
    response = api("POST", "/admin/plans", admin, json={**PLAN, "slug": "growth"})
    assert response.status_code == 409 and "already exists" in response.json()["detail"]
    assert sql("SELECT * FROM plans ORDER BY id") == before
    # Entries of earlier tests cannot be deleted, so only the newest one counts.
    [entry] = sql("SELECT action, target_id, outcome FROM admin_audit_events ORDER BY id DESC LIMIT 1")
    assert tuple(entry.values()) == ("plan.create", "growth", "refused")


def test_parallel_plans_with_one_slug(api, admin, sql):
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: api("POST", "/admin/plans", admin, json=PLAN).status_code, range(6)))
    assert sorted(codes) == [200] + [409] * 5
    assert len(sql("SELECT 1 FROM plans WHERE slug = 'team'")) == 1


# --- AI settings -----------------------------------------------------------------------------------


def test_parallel_first_requests_share_one_row_of_ai_settings(api, make_user, sql):
    for n in range(4):
        token = make_user(f"user{n}@example.com")
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda _: api("GET", "/settings/ai", token), range(8)))
        assert {a.status_code for a in answers} == {200}
        assert len({a.json()["id"] for a in answers}) == 1
    assert len(sql("SELECT 1 FROM ai_settings")) == 4


def test_first_request_waits_for_one_that_is_creating_the_settings(client, api, owner, sql):  # noqa: F811
    """The same race, but certain: the other transaction has inserted its row and not committed yet."""
    import time
    from sqlalchemy import text
    from app.core.database import engine

    async def insert():
        connection = await engine.connect()
        await connection.execute(text(
            "INSERT INTO ai_settings (created_at, updated_at, business_id, default_tone, custom_instructions, "
            "language_preference, automation_mode) SELECT now(), now(), id, 'Formal', 'Mine', 'English', 'Safe' FROM businesses"))
        return connection

    async def finish(connection):
        await connection.commit()
        await connection.close()

    other = client.portal.call(insert)
    with ThreadPoolExecutor(1) as pool:
        try:
            waiting = pool.submit(api, "PUT", "/settings/ai", owner, json={"language_preference": "Auto-detect"})
            for _ in range(100):
                if sql("SELECT 1 FROM pg_locks WHERE NOT granted"):
                    break
                time.sleep(0.05)
            else:
                pytest.fail("the request did not wait")
        finally:
            client.portal.call(finish, other)
        response = waiting.result(timeout=20)
    assert response.status_code == 200
    assert (response.json()["default_tone"], response.json()["language_preference"]) == ("Formal", "Auto-detect")


def test_defaults_of_ai_settings(api, owner):  # noqa: F811
    first = api("GET", "/settings/ai", owner).json()
    assert {k: v for k, v in first.items() if k not in ("id", "business_id")} == {
        "default_tone": "Warm", "language_preference": "Auto-detect", "automation_mode": "Safe",
        "custom_instructions": "Always thank customers warmly, keep replies short, and mention our business name."}
    assert api("GET", "/settings/ai", owner).json() == first


# --- Locations -------------------------------------------------------------------------------------

NEW = {"name": "Second", "address": "1 Road", "city": "Pune"}


@pytest.mark.parametrize("change", [
    {"name": ""}, {"name": "   "}, {"name": "\u00a0\t\n"}, {"name": "a\x00b"}, {"name": "x" * 256},
    {"auto_reply_mode": "banana"}, {"auto_reply_mode": ""}, {"auto_reply_mode": "auto"}, {"auto_reply_mode": 1},
])
def test_invalid_locations_are_refused(api, owner, location, sql, change):  # noqa: F811
    before = sql("SELECT * FROM locations")
    assert api("POST", "/locations", owner, json={**NEW, **change}).status_code == 422
    assert api("PUT", f"/locations/{location['id']}", owner, json=change).status_code == 422
    assert sql("SELECT * FROM locations") == before


def test_valid_locations_still_work(api, owner, location):  # noqa: F811
    for body_, mode in ((NEW, "Safe"), ({**NEW, "auto_reply_mode": None}, "Safe"), ({**NEW, "auto_reply_mode": "Auto"}, "Auto")):
        created = api("POST", "/locations", owner, json={**body_, "name": "  Café पुणे "})
        assert created.status_code == 201
        assert (created.json()["name"], created.json()["auto_reply_mode"]) == ("Café पुणे", mode)
    path = f"/locations/{location['id']}"
    assert api("PUT", path, owner, json={"auto_reply_mode": "Auto"}).json()["auto_reply_mode"] == "Auto"
    changed = api("PUT", path, owner, json={"city": "Delhi", "name": None, "auto_reply_mode": None}).json()
    assert (changed["name"], changed["city"], changed["auto_reply_mode"]) == (location["name"], "Delhi", "Auto")


def test_a_location_with_an_older_mode_can_still_be_edited(api, owner, location, sql):  # noqa: F811
    """The form sends the stored mode back with every change."""
    sql("UPDATE locations SET auto_reply_mode = 'Balanced'")
    path = f"/locations/{location['id']}"
    changed = api("PUT", path, owner, json={"city": "Delhi", "auto_reply_mode": "Balanced"})
    assert (changed.status_code, changed.json()["city"]) == (200, "Delhi")
    refused = api("PUT", path, owner, json={"auto_reply_mode": "banana"})
    assert (refused.status_code, refused.json()["code"]) == (422, "INVALID_AUTO_REPLY_MODE")
    assert api("PUT", path, owner, json={"auto_reply_mode": "Safe"}).json()["auto_reply_mode"] == "Safe"


# --- Length of replies -----------------------------------------------------------------------------


@pytest.mark.parametrize("letter", ["a", "é", "न", "🙏"])  # 1 to 4 bytes
def test_the_reply_limit_counts_bytes(owner, add, reply, letter):  # noqa: F811
    size = len(letter.encode())
    exact = letter * (LIMIT // size) + "a" * (LIMIT % size)
    assert len(exact.encode()) == LIMIT
    review_id = add(owner)["id"]
    refused = reply(review_id, exact + "a")
    assert (refused.status_code, refused.json()["code"]) == (422, "REPLY_TOO_LONG")
    accepted = reply(review_id, f"  {exact}\n")  # The spaces around it are not part of the reply
    assert accepted.status_code == 200 and accepted.json()["final_reply_text"] == exact


def test_a_draft_that_is_too_long_is_not_approved(api, owner, add, reply, sql):  # noqa: F811
    long, short = add(owner)["id"], add(owner)["id"]
    sql("UPDATE reviews SET ai_draft = :d WHERE id = :i", d="न" * 1366, i=long)
    assert reply(long, action="YES").json()["code"] == "REPLY_TOO_LONG"
    result = api("POST", "/reviews/bulk-action", owner, json={"review_ids": [long, short], "action": "YES"}).json()
    assert (result["updated"], result["too_long"], result["without_draft"]) == (1, 1, 0)
    assert "too long" in result["message"]
    [row] = sql("SELECT action_status, final_reply_text FROM reviews WHERE id = :i", i=long)
    assert (row["action_status"], row["final_reply_text"]) == ("WAITING", None)
    assert reply(long, action="SKIP").status_code == 200


def test_auto_mode_does_not_approve_a_draft_that_is_too_long(owner, add, gemini, sql):  # noqa: F811
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    assert add(owner)["action_status"] == "APPROVED"
    gemini.text = "न" * 1366
    saved = add(owner)
    assert (saved["action_status"], saved["final_reply_text"], saved["ai_draft"], saved["ai_status"]) == (
        "WAITING", None, "", "failed")


def test_an_older_long_reply_stays_and_can_be_confirmed_again(api, owner, add, reply, sql):  # noqa: F811
    review_id, long = add(owner)["id"], "x" * 4500
    sql("UPDATE reviews SET action_status = 'EDITED', user_action = 'EDIT', reply_status = 'Edited', final_reply_text = :t", t=long)
    assert reply(review_id, long).json()["final_reply_text"] == long
    assert reply(review_id, action="YES").json()["final_reply_text"] == long


# --- AI limit --------------------------------------------------------------------------------------


def test_reviews_are_saved_when_the_ai_limit_is_reached(api, owner, add, reply, gemini, sql):  # noqa: F811
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    add(owner)
    sql("UPDATE rate_limit_counters SET count = 60 WHERE key = :k", k=_ai_key(sql))
    asked = len(gemini.prompts)
    saved = [add(owner, rating=stars, text=f"Review {stars}") for stars in (1, 5)]
    assert len(gemini.prompts) == asked
    assert [(r["ai_status"], r["ai_draft"], r["action_status"], r["sentiment"], r["sentiment_source"]) for r in saved] == [
        ("failed", "", "WAITING", "Negative", "rating"), ("failed", "", "WAITING", "Positive", "rating")]
    # Asking the AI itself is still limited, and the review can be answered by hand.
    limited = api("POST", f"/reviews/{saved[0]['id']}/regenerate-ai", owner)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) > 0
    assert reply(saved[0]["id"], "Sorry").status_code == 200


def test_a_repeated_request_at_the_ai_limit_saves_once(owner, add, sql):  # noqa: F811
    from uuid import uuid4
    add(owner)
    sql("UPDATE rate_limit_counters SET count = 60 WHERE key = :k", k=_ai_key(sql))
    request_id = str(uuid4())
    assert add(owner, request_id=request_id)["id"] == add(owner, request_id=request_id)["id"]
    assert len(sql("SELECT 1 FROM reviews")) == 2


def test_the_limit_of_manual_changes_still_holds(owner, add, sql):  # noqa: F811
    from app.core import rate_limit
    add(owner)
    business = sql("SELECT id FROM businesses")[0]["id"]
    sql("UPDATE rate_limit_counters SET count = 120 WHERE key = :k", k=rate_limit._key("manual-review", str(business)))
    add(owner, status=429)
    assert len(sql("SELECT 1 FROM reviews")) == 1


def _ai_key(sql):
    from app.core import rate_limit
    return rate_limit._key("ai", str(sql("SELECT id FROM businesses")[0]["id"]))

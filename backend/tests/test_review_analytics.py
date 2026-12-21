"""What the dashboard says about reviews imported from Google. Google is simulated."""
from datetime import datetime, timedelta, timezone

import pytest

from tests.test_google import connect, google, start, user  # noqa: F401
from tests.test_google_review_sync import at_google, stored, sync  # noqa: F401
from tests.test_google_reviews import linked, review  # noqa: F401

NOW = datetime.now(timezone.utc)
OLD = "2021-03-04T05:06:07Z"


def ago(**time):
    return (NOW - timedelta(**time)).isoformat()


def at(when, review_id="r1", **changes):
    return review(review_id, createTime=when, updateTime=when, **changes)


def replied(when, state=None):
    return {"comment": "Thanks", "updateTime": when, **({"reviewReplyState": state} if state else {})}


@pytest.fixture
def totals_allowed(monkeypatch):
    """As if Google had confirmed that owners may see totals of their reviews."""
    monkeypatch.setattr("app.core.config.settings.GOOGLE_REVIEW_AGGREGATION_ALLOWED", True)


needs_totals = pytest.mark.usefixtures("totals_allowed")

PUBLISH = "UPDATE reviews SET google_posting_status = 'POSTED', google_posting_attempted_at = now() - interval '%s'"


@pytest.fixture
def admin(api, make_user, sql):
    def run(path):
        token = make_user("admin@example.com")
        sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")
        response = api("GET", f"/admin{path}", token)
        assert response.status_code == 200, response.text
        return response.json()
    return run


@pytest.fixture
def imported(sync, at_google):  # noqa: F811
    def run(*reviews):
        at_google.only(*reviews)
        sync()
    return run


@pytest.fixture
def overview(api, linked):  # noqa: F811
    return lambda query="": api("GET", f"/analytics/overview{query}", linked).json()


@pytest.fixture
def add_manual(api, linked, sql):  # noqa: F811
    def run(name="Manual", rating=5):
        location = sql("SELECT location_id l FROM google_location_links")[0]["l"]
        response = api("POST", "/reviews", linked, json={
            "location_id": location, "reviewer_name": name, "source": "in_person", "not_from_google": True, "rating": rating, "text": "x"})
        assert response.status_code == 201, response.text
        return response.json()["id"]
    return run


@pytest.fixture
def act(api, linked, stored):  # noqa: F811
    def run(action, review_id="r1", **body):
        response = api("PUT", f"/reviews/{stored()[review_id]['id']}/action", linked, json={"action": action, **body})
        assert response.status_code == 200, response.text
    return run


def weeks(data, name):
    return [week[name] for week in data["reviews_trend"]]


# --- Imported history is not new --------------------------------------------------------


@needs_totals
def test_history_is_in_the_totals_but_not_in_recent_periods(imported, overview):
    imported(at(OLD, "r1"), at(ago(days=20), "r2"), at(ago(days=2), "r3"))
    assert [overview(q)["total_reviews"] for q in ("", "?days=0", "?days=365", "?days=30", "?days=7")] == [3, 3, 2, 2, 1]
    assert overview("?days=7")["locations_performance"][-1]["totalReviews"] == 1


@needs_totals
def test_history_is_not_activity(imported, overview):
    imported(at(OLD, starRating="ONE"), at(OLD, "r2"))
    data = overview()
    assert data["recent_activity"] == [] and weeks(data, "reviews") == [0] * 6


def test_activity_has_the_date_of_the_review(imported, overview):
    imported(at(ago(days=9), "r1", reviewer={"displayName": "Asha"}), at(ago(days=3), "r2", starRating="TWO"))
    activity = overview()["recent_activity"]
    day = NOW - timedelta(days=3)
    assert [(a["who"], a["what"], a["tone"]) for a in activity] == [
        ("Google user", "left a 2★ review", "review"), ("Asha", "left a 5★ review", "review")]
    assert activity[0]["when"] == f"{day.day} {day:%b %Y}"


@needs_totals
def test_trend_counts_weeks_and_invents_nothing(imported, overview):
    assert weeks(overview(), "reviews") == weeks(overview(), "replies") == [0] * 6
    imported(
        at(OLD, "r1", reviewReply=replied(ago(days=1))),
        at(ago(days=1), "r2", reviewReply=replied(ago(hours=1), "PENDING")),
        at(ago(days=8), "r3"), at(ago(days=41), "r4"), at(ago(days=43), "r5"),
    )
    data = overview("?days=7")
    assert weeks(data, "reviews") == [1, 0, 0, 0, 1, 1]
    # Replies that were found on Google are not ours.
    assert weeks(data, "replies") == [0] * 6


@needs_totals
def test_review_dated_slightly_in_the_future_is_new(imported, overview):
    """The clocks of Google and this server differ."""
    imported(at((NOW + timedelta(minutes=5)).isoformat()))
    data = overview("?days=7")
    assert data["total_reviews"] == len(data["recent_activity"]) == weeks(data, "reviews")[-1] == 1


@needs_totals
def test_manual_reviews_count_from_when_they_were_added(add_manual, overview, sql):
    add_manual()
    sql("UPDATE reviews SET created_at = now() - interval '10 days'")
    assert (overview("?days=30")["total_reviews"], overview("?days=7")["total_reviews"]) == (1, 0)
    assert weeks(overview(), "reviews") == [0, 0, 0, 0, 1, 0]


def test_inbox_and_alerts_list_history_below_newer_reviews(api, linked, imported, add_manual, make_user, sql):  # noqa: F811
    add_manual("New", rating=1)
    imported(at(OLD, starRating="ONE", reviewer={"displayName": "Old"}))
    for path in ("/reviews", "/reviews/alerts/negative"):
        rows = api("GET", path, linked).json()
        assert [r["reviewer_name"] for r in rows["items"]] == ["New", "Old"]
    admin = make_user("admin@example.com")
    sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")
    assert [r["source"] for r in api("GET", "/admin/reviews", admin).json()] == ["Manual", "Google"]


# --- Replies that exist on Google are not pending --------------------------------------------


@needs_totals
@pytest.mark.parametrize("state,pending", [(None, 0), ("APPROVED", 0), ("PENDING", 0), ("REJECTED", 1)])
def test_existing_replies_are_not_pending(api, linked, imported, overview, make_user, sql, state, pending):  # noqa: F811
    imported(at(ago(days=2), starRating="ONE", reviewReply=replied(ago(days=1), state)), at(ago(days=3), "r2"))
    data = overview()
    expected = 1 + pending
    # No alert was sent for an imported review.
    assert (data["pending_replies"], data["whatsapp_pending"]) == (expected, 0)
    assert data["locations_performance"][-1]["pendingReplies"] == expected
    # The lists behind these numbers agree with them.
    for status in ("new", "pending approval"):
        assert len(api("GET", "/reviews", linked, params={"status": status}).json()["items"]) == expected
    assert len(api("GET", "/reviews/alerts/negative", linked).json()["items"]) == pending

    admin = make_user("admin@example.com")
    sql("UPDATE users SET role = 'ADMIN' WHERE email = 'admin@example.com'")
    for path in ("/admin/businesses", "/admin/locations"):
        assert sum(row["pending_replies"] for row in api("GET", path, admin).json()) == expected


@needs_totals
def test_a_decision_is_not_pending(imported, overview, act):
    imported(at(ago(days=1)), at(ago(days=1), "r2"), at(ago(days=1), "r3"), at(ago(days=1), "r4"))
    act("YES", "r1", reply_text="Thanks")
    act("SKIP", "r2")
    act("EDIT", "r3", reply_text="Thanks")
    assert overview()["pending_replies"] == 1


def test_handled_negative_review_stays_in_the_alerts(api, linked, imported, act):  # noqa: F811
    imported(at(ago(days=1), starRating="ONE"))
    act("SKIP")
    imported(at(ago(days=1), starRating="ONE", reviewReply=replied(ago(hours=1))))
    assert [r["action_status"] for r in api("GET", "/reviews/alerts/negative", linked).json()["items"]] == ["SKIPPED"]


# --- TickReply does not claim what it did not do ------------------------------------------------


def test_existing_reply_is_not_our_work(imported, overview):
    imported(at(ago(days=2), reviewReply=replied(ago(days=1), "APPROVED")))
    data = overview()
    [event] = data["recent_activity"]
    assert (event["who"], event["what"], event["tone"]) == (
        "Google user", "left a 5★ review · has a reply on Google", "review")
    assert data["onboarding"]["first_reply"] is False
    assert (data["replies_posted"], data["replies_approved"]) == (0, 0)


def test_approval_is_not_a_publication(imported, overview, act):
    imported(at(ago(days=2)))
    act("YES", reply_text="Thanks")
    data = overview()
    [event] = data["recent_activity"]
    assert (event["who"], event["what"], event["tone"]) == (
        "Google user", "left a 5★ review · reply approved, not published", "review")
    assert data["onboarding"]["first_reply"] is True
    assert (data["replies_posted"], data["replies_approved"]) == (0, 1)
    assert weeks(data, "replies") == [0] * 6


def test_approval_does_not_claim_the_reply_on_google(imported, overview, act):
    imported(at(ago(days=2)))
    act("YES", reply_text="Ours")
    imported(at(ago(days=2), reviewReply=replied(ago(days=1), "APPROVED")))
    assert overview()["recent_activity"][0]["what"] == "left a 5★ review · has a reply on Google"


def test_only_what_we_published_is_ours(imported, overview, sql):
    """Nothing publishes yet; this is the state that publishing will write."""
    imported(at(OLD, reviewer={"displayName": "Asha"}, reviewReply=replied(ago(hours=2))))
    sql("UPDATE reviews SET google_posting_status = 'POSTED', google_posting_attempted_at = now() - interval '2 hours'")
    [event] = overview()["recent_activity"]
    assert (event["who"], event["what"], event["tone"]) == ("You", "posted reply for Asha", "posted")


# --- Replies Posted: only what Google confirmed ---------------------------------------------------


def test_every_way_to_approve_is_not_a_publication(api, linked, add_manual, imported, overview, sql, admin):  # noqa: F811
    imported(at(ago(days=1)), at(ago(days=1), "r2"))
    yes, edit = sql("SELECT id FROM reviews WHERE google_review_id = 'r1'")[0]["id"], add_manual()
    sql("UPDATE reviews SET ai_draft = 'Ours' WHERE google_review_id = 'r1'")
    api("POST", "/reviews/bulk-action", linked, json={"review_ids": [yes], "action": "YES"})
    api("PUT", f"/reviews/{edit}/action", linked, json={"action": "EDIT", "reply_text": "Mine"})
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    automatic = add_manual("Automatic")
    assert sql("SELECT action_status s FROM reviews WHERE id = :i", i=automatic)[0]["s"] == "APPROVED"

    data = overview()
    assert (data["replies_posted"], data["replies_approved"]) == (0, 3)
    assert weeks(data, "replies") == [0] * 6
    assert admin("/overview")["replies_per_month"] == 0


@pytest.mark.parametrize("posting,state,count", [
    ("POSTED", None, 1), ("POSTED", "APPROVED", 1), ("POSTED", "PENDING", 0), ("POSTED", "REJECTED", 0),
    ("PENDING", None, 0), ("FAILED", None, 0), ("PENDING", "APPROVED", 0),
])
def test_posted_needs_our_publication_and_google_confirmation(imported, overview, act, sql, admin, posting, state, count):
    imported(at(OLD, reviewReply=replied(ago(hours=1), state)))
    act("YES", reply_text="Ours")
    sql(PUBLISH % "1 hour")
    sql("UPDATE reviews SET google_posting_status = :s", s=posting)
    data = overview()
    assert (data["replies_posted"], weeks(data, "replies")[-1], data["replies_approved"]) == (count, count, 1)
    assert sum(1 for a in data["recent_activity"] if a["tone"] == "posted") == count
    assert sum(l["replies_posted"] for l in admin("/locations")) == count


def test_replies_count_from_when_they_were_published(imported, overview, sql, admin):
    imported(at(OLD), at(ago(hours=3), "r2"))
    sql(PUBLISH % "40 days")
    sql((PUBLISH + " WHERE google_review_id = 'r1'") % "10 days")
    assert [overview(q)["replies_posted"] for q in ("", "?days=30", "?days=7")] == [2, 1, 0]
    assert weeks(overview("?days=7"), "replies") == [1, 0, 0, 0, 1, 0]
    assert admin("/overview")["replies_per_month"] == 1


def test_approvals_have_no_date_and_so_no_number_for_a_period(imported, overview, act):
    imported(at(ago(days=1)))
    act("YES", reply_text="Ours")
    assert [overview(q)["replies_approved"] for q in ("", "?days=0", "?days=7")] == [1, 1, None]


@pytest.mark.parametrize("state,note,in_list", [
    ("PENDING", " · Google is checking the reply", 0), ("APPROVED", " · has a reply on Google", 1), ("REJECTED", "", 0),
])
def test_existing_reply_states(api, linked, imported, overview, state, note, in_list):  # noqa: F811
    imported(at(ago(days=2), reviewReply=replied(ago(days=1), state)))
    assert overview()["recent_activity"][0]["what"] == "left a 5★ review" + note
    assert len(api("GET", "/reviews", linked, params={"status": "replied"}).json()["items"]) == in_list


def test_reply_on_google_is_listed_as_replied_after_an_approval(api, linked, imported, act):  # noqa: F811
    imported(at(ago(days=2)))
    act("YES", reply_text="Ours")
    assert api("GET", "/reviews", linked, params={"status": "replied"}).json()["items"] == []
    imported(at(ago(days=2), reviewReply=replied(ago(days=1))))
    assert len(api("GET", "/reviews", linked, params={"status": "replied"}).json()["items"]) == 1


def test_old_posted_status_of_a_manual_review_is_an_approval(api, linked, add_manual, overview, sql):  # noqa: F811
    add_manual()
    sql("UPDATE reviews SET user_action = 'YES', reply_status = 'Posted', action_status = 'APPROVED'")
    [row] = api("GET", "/reviews", linked).json()["items"]
    assert row["reply_status"] == "Approved"
    assert api("GET", "/reviews", linked, params={"status": "replied"}).json()["items"] == []
    assert overview()["replies_posted"] == 0


# --- What nothing records is not shown ----------------------------------------------------------------


def test_unrecorded_metrics_are_unavailable(imported, add_manual, overview, act, sql, totals_allowed):
    """Also when totals are allowed, and with replies, for which these were invented before."""
    imported(at(ago(days=1)))
    add_manual()
    act("YES", reply_text="Ours")
    sql((PUBLISH + " WHERE google_review_id = 'r1'") % "1 hour")
    for query in ("", "?days=7"):
        data = overview(query)
        assert (data["avg_response_time"], data["tone_usage"], data["auto_replies"]) == (None, None, None)


def test_whatsapp_counts_alerts_that_wait_for_an_answer(api, linked, add_manual, overview, twilio, opt_in):  # noqa: F811
    opt_in()
    ids = [add_manual(f"Unhappy {i}", rating=1) for i in range(3)]
    add_manual("Happy")
    twilio.fail = True
    add_manual("Not delivered", rating=1)
    assert overview()["whatsapp_pending"] == 3
    api("PUT", f"/reviews/{ids[0]}/action", linked, json={"action": "SKIP"})
    assert overview()["whatsapp_pending"] == 2


# --- No totals of Google reviews until Google allows them ---------------------------------------------


TOTALS = ("total_reviews", "average_rating", "pending_replies", "negative_reviews", "rating_distribution")


@pytest.fixture
def locations(api, linked):  # noqa: F811
    return lambda: api("GET", "/locations", linked).json()


def location_totals(location):
    return [location[k] for k in ("rating", "total_reviews", "pending_replies", "negative_reviews")]


def test_aggregation_is_off_by_default():
    from app.core.config import Settings
    assert Settings.model_fields["GOOGLE_REVIEW_AGGREGATION_ALLOWED"].default is False


def test_google_reviews_have_no_totals(imported, add_manual, overview, locations, admin):
    imported(at(ago(days=1), starRating="ONE"), at(OLD, "r2"))
    add_manual()
    for query in ("", "?days=7"):
        data = overview(query)
        assert data["review_totals_available"] is False
        assert [data[k] for k in TOTALS] == [None] * 5 and weeks(data, "reviews") == [None] * 6
        performance = data["locations_performance"][-1]
        assert [performance[k] for k in ("rating", "totalReviews", "pendingReplies", "negativeReviews")] == [None] * 4
    assert location_totals(locations()[-1]) == [None] * 4
    assert admin("/overview")["reviews_per_month"] is None


def test_admin_lists_have_no_totals_of_google_reviews(imported, admin):
    imported(at(ago(days=1)))
    rows = admin("/businesses")
    linked_row = next(r for r in rows if r["locations_count"] and r["total_reviews"] is None)
    assert location_totals(linked_row) == [None] * 4
    # The administrator's own business has no Google reviews.
    assert [r["total_reviews"] for r in rows if r is not linked_row] == [0]


def test_reviews_remain_readable_without_totals(api, linked, imported, overview):  # noqa: F811
    imported(at(ago(days=1), starRating="ONE"), at(OLD, "r2"))
    assert len(api("GET", "/reviews", linked).json()["items"]) == 2
    assert all(r["from_google"] for r in api("GET", "/reviews/alerts/negative", linked).json()["items"])
    assert len(overview()["recent_activity"]) == 1


def test_a_linked_location_has_no_totals_before_its_first_import(add_manual, overview, locations):
    """The one manual review would look like the total on Google."""
    add_manual()
    assert overview()["total_reviews"] is None and location_totals(locations()[-1]) == [None] * 4


def test_imported_reviews_have_no_totals_after_unlinking(imported, overview, locations, sql):
    imported(at(ago(days=1)))
    sql("DELETE FROM google_location_links")
    assert overview()["total_reviews"] is None and location_totals(locations()[-1]) == [None] * 4


def test_only_locations_with_google_lose_their_totals(api, linked, imported, overview, locations):  # noqa: F811
    imported(at(ago(days=1)))
    other = api("POST", "/locations", linked, json={"name": "Second", "address": "a", "city": "c"}).json()
    assert location_totals(other) == [None, 0, 0, 0]
    api("POST", "/reviews", linked, json={"location_id": other["id"], "reviewer_name": "Asha", "source": "in_person", "not_from_google": True, "rating": 2, "text": "x"})
    totals = {l["name"]: location_totals(l) for l in locations()}
    assert totals.pop("Second") == [2.0, 1, 1, 1]
    # The location from signup is not linked, and has no reviews.
    assert sorted(totals.values(), key=str) == [[None, 0, 0, 0], [None] * 4]
    data = overview()
    assert data["total_reviews"] is None
    assert sorted((l["totalReviews"] for l in data["locations_performance"]), key=str) == [0, 1, None]


# --- Location counters ----------------------------------------------------------------------------------


@pytest.fixture
def unlinked(api, make_user):
    token = make_user()
    location = api("GET", "/locations", token).json()[0]["id"]

    def add(rating):
        return api("POST", "/reviews", token, json={
            "location_id": location, "reviewer_name": "Asha", "source": "in_person", "not_from_google": True, "rating": rating, "text": "x"}).json()["id"]
    return token, location, add


def test_location_counters_follow_the_reviews(api, unlinked, sql):
    token, location, add = unlinked
    totals = lambda: location_totals(api("GET", "/locations", token).json()[0])  # noqa: E731
    assert totals() == [None, 0, 0, 0]
    ids = [add(rating) for rating in (5, 4, 1)]
    assert totals() == [3.33, 3, 3, 1]
    api("PUT", f"/reviews/{ids[0]}/action", token, json={"action": "YES"})
    api("PUT", f"/reviews/{ids[2]}/action", token, json={"action": "SKIP"})
    assert totals() == [3.33, 3, 1, 1]
    sql("DELETE FROM reviews WHERE id = :i", i=ids[2])
    assert totals() == [4.5, 2, 1, 0]
    # Leftovers in the old columns are never shown.
    sql("UPDATE locations SET rating = 1, total_reviews = 99, pending_replies = 99, negative_reviews = 99")
    renamed = api("PUT", f"/locations/{location}", token, json={"name": "Renamed"}).json()
    assert (renamed["name"], location_totals(renamed)) == ("Renamed", [4.5, 2, 1, 0])


def test_manual_reviews_have_totals_everywhere(api, unlinked, admin):
    token, location, add = unlinked
    empty = api("GET", "/analytics/overview", token).json()
    assert (empty["review_totals_available"], empty["total_reviews"], empty["average_rating"]) == (True, 0, None)
    add(5), add(2)
    data = api("GET", "/analytics/overview", token).json()
    assert [data[k] for k in TOTALS[:4]] == [2, 3.5, 2, 1]
    assert [d["count"] for d in data["rating_distribution"]] == [1, 0, 0, 1, 0]
    assert weeks(data, "reviews") == [0, 0, 0, 0, 0, 2]
    # Not the invented minimum of 120.
    assert admin("/overview")["reviews_per_month"] == 2


def test_without_locations_nothing_is_invented(api, unlinked):
    token, location, _ = unlinked
    assert api("DELETE", f"/locations/{location}", token).status_code == 204
    data = api("GET", "/analytics/overview", token).json()
    assert (data["total_reviews"], data["average_rating"], data["replies_posted"]) == (0, None, 0)
    assert data["locations_performance"] == data["recent_activity"] == []


# --- Dates ----------------------------------------------------------------------------------------------


def test_manual_review_does_not_stay_just_now(api, linked, add_manual, sql, admin):  # noqa: F811
    add_manual()
    sql("UPDATE reviews SET created_at = '2024-02-03T12:00:00Z'")
    assert api("GET", "/reviews", linked).json()["items"][0]["review_date"] == "3 Feb 2024"
    assert admin("/reviews")[0]["date"] == "3 Feb 2024"
    sql("UPDATE reviews SET review_date = '2 days ago'")
    assert api("GET", "/reviews", linked).json()["items"][0]["review_date"] == "2 days ago"


def test_an_edited_old_review_keeps_its_original_date(api, linked, imported, overview, totals_allowed):  # noqa: F811
    imported(review("r1", createTime=OLD, updateTime=ago(days=1)))
    assert api("GET", "/reviews", linked).json()["items"][0]["review_date"] == "4 Mar 2021"
    assert overview("?days=30")["total_reviews"] == 0 and overview()["recent_activity"] == []

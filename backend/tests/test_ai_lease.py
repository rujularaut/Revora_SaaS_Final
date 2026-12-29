"""One AI call per review and revision, however many requests and workers ask, and previews in the right language.
Gemini is a server in this test and OpenAI a mocked transport, as in test_ai_reliability.py."""
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.conftest import BACKEND
from tests.test_ai_reliability import (  # noqa: F401
    GOOD, HINDI, HINGLISH, gemini_answer, google, openai, openai_answer,
)
from tests.test_manual_reviews import add, body, owner  # noqa: F401
from tests.test_security_hardening import setting  # noqa: F401

N = 4


@pytest.fixture
def waiting(client, monkeypatch):
    """Set once all other requests wait for the first one."""
    from app.core import ai_lease
    everybody, waiters, original = threading.Event(), set(), ai_lease._is_held

    async def is_held(key):
        import asyncio
        waiters.add(id(asyncio.current_task()))
        if len(waiters) == N - 1:
            everybody.set()
        return await original(key)
    monkeypatch.setattr(ai_lease, "_is_held", is_held)
    monkeypatch.setattr(ai_lease, "POLL_SECONDS", 0.05)
    return everybody


@pytest.fixture
def review(owner, add, gemini, sql):  # noqa: F811
    """Without a draft yet."""
    saved = add(owner)
    sql("UPDATE reviews SET ai_draft = '', ai_status = 'failed', ai_engine = NULL, ai_model = NULL, ai_generated_at = NULL")
    gemini.prompts.clear()
    return saved["id"]


@pytest.fixture
def again(api, owner):  # noqa: F811
    return lambda review_id: api("POST", f"/reviews/{review_id}/regenerate-ai", owner)


@pytest.fixture
def held(client, sql):
    """The row that another worker would leave, and the leases that there are."""
    from app.core import ai_lease
    from app.routers.reviews import _basis_of_draft

    class Leases:
        def key(self, review_id):
            [row] = sql("SELECT * FROM reviews WHERE id = :i", i=review_id)
            return ai_lease.lease_key(review_id, _basis_of_draft(type("Row", (), dict(row))))

        def hold(self, review_id, seconds):
            sql("INSERT INTO rate_limit_counters (key, count, expires_at) VALUES (:k, 7, now() + make_interval(secs => :s))",
                k=self.key(review_id), s=seconds)

        def holder(self, review_id):
            return [row["count"] for row in sql("SELECT count FROM rate_limit_counters WHERE key = :k", k=self.key(review_id))]
    return Leases()


def at_once(call, *arguments):
    with ThreadPoolExecutor(len(arguments)) as pool:
        return list(pool.map(call, arguments))


# --- One call ---------------------------------------------------------------------------------------


def test_many_requests_make_one_call(google, review, again, waiting, held, sql):  # noqa: F811
    google.requests.clear()
    google.together = waiting
    answers = at_once(again, *[review] * N)
    assert [answer.status_code for answer in answers] == [200] * N and waiting.is_set()
    assert len(google.requests) == 1
    assert {answer.json()["ai_draft"] for answer in answers} == {GOOD} and held.holder(review) == []
    # The next click is a new request.
    google.answers = [gemini_answer(f"{GOOD} Again")]
    assert again(review).json()["ai_draft"] == f"{GOOD} Again" and len(google.requests) == 2
    # Those who only waited are not counted against the limit of the business: one add, two calls.
    from app.core.rate_limit import _key
    [business] = sql("SELECT id FROM businesses")
    assert sql("SELECT count FROM rate_limit_counters WHERE key = :k", k=_key("ai", str(business["id"])))[0]["count"] == 3


@pytest.mark.parametrize("answer,calls", [((400, {}), 1), ((500, {}), 2), (gemini_answer("Thank you for", "MAX_TOKENS"), 2)])
def test_a_failure_counts_for_all_who_waited(google, review, again, waiting, held, api, owner, answer, calls):  # noqa: F811
    google.requests.clear()
    google.answers, google.together = [answer], waiting
    before = api("GET", f"/reviews/{review}", owner).json()
    answers = at_once(again, *[review] * N)
    assert [(a.status_code, a.json()["code"]) for a in answers] == [(503, "AI_UNAVAILABLE")] * N
    assert len(google.requests) == calls  # The attempts of one generation, as before
    assert api("GET", f"/reviews/{review}", owner).json() == before and held.holder(review) == []
    google.answers = [gemini_answer()]
    assert again(review).json()["ai_draft"] == GOOD


def test_the_fallback_to_openai_is_one_call_too(openai, gemini, review, again, waiting):  # noqa: F811
    openai.requests.clear()
    openai.delay = 1.5
    answers = at_once(again, *[review] * N)
    assert [(a.status_code, a.json()["ai_engine"]) for a in answers] == [(200, "live_openai")] * N
    assert (len(gemini.prompts), len(openai.requests)) == (1, 1)


def test_other_reviews_do_not_wait(google, owner, add, again):  # noqa: F811
    ids = [add(owner)["id"], add(owner)["id"]]
    google.requests.clear()
    google.together = threading.Barrier(2)  # Neither gets an answer before both have asked
    assert [a.status_code for a in at_once(again, *ids)] == [200, 200] and len(google.requests) == 2


def test_a_new_revision_does_not_wait_for_the_old_one(gemini, review, again, held, sql):
    held.hold(review, 60)
    sql("UPDATE reviews SET text = 'Another text'")
    assert again(review).status_code == 200 and len(gemini.prompts) == 1


def test_a_change_during_the_call_is_told_to_all(google, review, again, waiting, sql):  # noqa: F811
    google.requests.clear()

    class Change:
        def wait(self, seconds):
            waiting.wait(seconds)
            sql("UPDATE reviews SET text = 'Another text'")
    google.together = Change()
    answers = at_once(again, *[review] * N)
    assert [a.json()["code"] for a in answers] == ["REVIEW_CHANGED"] * N and len(google.requests) == 1
    assert sql("SELECT ai_draft FROM reviews")[0]["ai_draft"] == ""


def test_a_draft_saved_before_the_lease_is_the_answer(gemini, review, again, sql, monkeypatch):
    """The first request finishes just after the second one has read the review."""
    from app.core import ai_lease
    original = ai_lease.acquire

    async def late(key):
        from sqlalchemy import text
        from app.core.database import engine
        async with engine.begin() as connection:
            await connection.execute(text("UPDATE reviews SET ai_draft = 'First', ai_generated_at = now()"))
        return await original(key)
    monkeypatch.setattr(ai_lease, "acquire", late)
    assert again(review).json()["ai_draft"] == "First" and gemini.prompts == []


# --- Other workers and stale leases -----------------------------------------------------------------


def test_a_request_waits_for_another_worker(gemini, review, again, held, sql, waiting):
    held.hold(review, 60)
    with ThreadPoolExecutor(1) as pool:
        answer = pool.submit(again, review)
        time.sleep(0.5)
        assert not answer.done()
        sql("UPDATE reviews SET ai_draft = 'Elsewhere', ai_status = 'generated', ai_generated_at = now()")
        sql("DELETE FROM rate_limit_counters WHERE count = 7")
        assert answer.result(10).json()["ai_draft"] == "Elsewhere"
    assert gemini.prompts == []


def test_a_worker_that_died_is_replaced_once(google, review, again, waiting, held):  # noqa: F811
    """Another process takes the lease and ends without releasing it."""
    script = ("import asyncio, sys\nfrom app.core import ai_lease\n"
              "ai_lease.lease_seconds = lambda: 4\nprint(asyncio.run(ai_lease.acquire(sys.argv[1])))")
    google.requests.clear()
    done = subprocess.run([sys.executable, "-c", script, held.key(review)], cwd=BACKEND, env=os.environ,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert held.holder(review) == [int(done.stdout.split()[-1])]
    answers = at_once(again, *[review] * N)
    assert [a.status_code for a in answers] == [200] * N and len(google.requests) == 1
    assert held.holder(review) == []


def test_waiting_ends(gemini, review, again, held, waiting, monkeypatch):
    from app.core import ai_lease
    held.hold(review, 600)
    monkeypatch.setattr(ai_lease, "lease_seconds", lambda: 0.5)
    refused = again(review)
    assert (refused.status_code, refused.json()["code"], gemini.prompts) == (503, "AI_UNAVAILABLE", [])
    assert held.holder(review) == [7]


def test_only_the_holder_releases(client, held, review):
    from app.core import ai_lease
    held.hold(review, 60)
    client.portal.call(ai_lease.release, held.key(review), 8)
    assert held.holder(review) == [7]
    client.portal.call(ai_lease.release, held.key(review), 7)
    assert held.holder(review) == []


def test_a_crash_or_a_reached_limit_releases_the_lease(client, review, again, held, monkeypatch, sql):
    from fastapi import HTTPException
    from app.routers import reviews

    async def crash(**_):
        raise RuntimeError("x")

    async def limited(_):
        raise HTTPException(429, "Too many")
    with monkeypatch.context() as patch:
        patch.setattr(reviews, "generate_ai_reply", crash)
        with pytest.raises(RuntimeError):
            again(review)
    assert held.holder(review) == []
    with monkeypatch.context() as patch:
        patch.setattr(reviews, "enforce_ai", limited)
        assert again(review).status_code == 429
    assert held.holder(review) == [] and again(review).status_code == 200


def test_a_cancelled_request_releases_the_lease(client, held, review):
    import asyncio
    from app.core import ai_lease
    key = held.key(review)

    async def run():
        async def request():
            holder = await ai_lease.acquire(key)
            try:
                await asyncio.sleep(60)
            finally:
                await ai_lease.release(key, holder)
        task = asyncio.ensure_future(request())
        await asyncio.sleep(0.5)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()  # Again, while it is releasing
        await asyncio.wait([task])
        await asyncio.sleep(0.5)
    client.portal.call(run)
    assert held.holder(review) == []


def test_the_lease_outlasts_the_longest_generation(client, setting):  # noqa: F811
    from app.core import ai, ai_lease
    setting(GEMINI_TIMEOUT_SECONDS=90)
    assert ai_lease.lease_seconds() >= 90 + ai.OPENAI_TIMEOUT_SECONDS + 30


# --- Preview ----------------------------------------------------------------------------------------

ENGLISH_REVIEW, HINDI_REVIEW = "The food was good and the staff were kind", "खाना बहुत अच्छा था"
HINGLISH_REVIEW = "Khana bahut accha tha aur staff bhi"


@pytest.fixture
def preview(api, owner, sql):  # noqa: F811
    def run(language, review=ENGLISH_REVIEW, rating=5):
        api("GET", "/settings/ai", owner)
        sql("UPDATE ai_settings SET language_preference = :v", v=language)  # Older values can only be stored already
        response = api("POST", "/settings/ai/preview", owner, json={
            "review_text": review, "rating": rating, "reviewer_name": "Asha", "language_preference": language})
        assert response.status_code == 200, response.text
        assert sql("SELECT language_preference v FROM ai_settings")[0]["v"] == language
        return response.json()["ai_status"], response.json()["generated_draft"]
    return run


@pytest.mark.parametrize("rating", [1, 3, 5])
@pytest.mark.parametrize("language,review,status", [
    ("English", ENGLISH_REVIEW, "fallback"), ("English", HINDI_REVIEW, "fallback"),
    ("Hindi", ENGLISH_REVIEW, "unavailable"), ("Hindi", HINDI_REVIEW, "unavailable"),
    ("Hinglish", ENGLISH_REVIEW, "unavailable"), ("Hinglish", HINGLISH_REVIEW, "unavailable"),
    ("Auto-detect", ENGLISH_REVIEW, "fallback"), ("Auto-detect", HINDI_REVIEW, "unavailable"),
    ("Auto-detect", HINGLISH_REVIEW, "unavailable"), ("Auto-detect", "👍", "fallback"),
    ("Marathi", ENGLISH_REVIEW, "unavailable"),
])
def test_a_preview_without_ai_is_never_in_another_language(preview, gemini, language, review, status, rating):
    gemini.fail = True
    state, text = preview(language, review, rating)
    assert state == status and (("Asha" in text) if status == "fallback" else text == "")


@pytest.mark.parametrize("language,review,reply", [
    ("English", ENGLISH_REVIEW, GOOD), ("Hindi", ENGLISH_REVIEW, HINDI), ("Hinglish", ENGLISH_REVIEW, HINGLISH),
    ("Auto-detect", HINDI_REVIEW, HINDI),
])
def test_a_preview_by_ai_is_as_before(preview, gemini, language, review, reply):
    gemini.text = reply
    assert preview(language, review) == ("generated", reply)


def test_a_reply_in_the_wrong_language_is_no_preview(preview, gemini):
    gemini.text = GOOD
    assert preview("Hindi") == ("unavailable", "") and len(gemini.prompts) == 2


@pytest.mark.parametrize("status", ["fallback", "unavailable"])
def test_a_template_is_never_a_draft(api, owner, add, again, sql, monkeypatch, status):  # noqa: F811
    """Even if the AI module gave one to a review by mistake."""
    from app.routers import reviews

    async def template(**_):
        return {"reply": "Standard text", "engine": "template_fallback", "model": None, "tone": "Warm", "status": status}
    monkeypatch.setattr(reviews, "generate_ai_reply", template)
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    saved = add(owner, rating=5)
    assert (saved["ai_draft"], saved["ai_status"], saved["action_status"], saved["final_reply_text"]) == ("", "failed", "WAITING", None)
    assert again(saved["id"]).json()["code"] == "AI_UNAVAILABLE"
    assert sql("SELECT ai_draft FROM reviews")[0]["ai_draft"] == ""

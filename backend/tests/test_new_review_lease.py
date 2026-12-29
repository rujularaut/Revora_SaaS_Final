"""The same new review submitted several times at once asks the AI once. Gemini is a server in this test and
OpenAI a mocked transport, as in test_ai_reliability.py."""
import asyncio
import os
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
import pytest

from tests.conftest import BACKEND
from tests.test_ai_lease import N, at_once, waiting  # noqa: F401
from tests.test_ai_reliability import GOOD, gemini_answer, google, openai  # noqa: F401
from tests.test_manual_reviews import add, body, owner  # noqa: F401
from tests.test_security_hardening import setting  # noqa: F401


@pytest.fixture
def submit(api, owner, body):  # noqa: F811
    return lambda data: api("POST", "/reviews", owner, json=data)


@pytest.fixture
def new(owner, body):  # noqa: F811
    return lambda **changes: body(owner, **{"request_id": str(uuid4()), **changes})


@pytest.fixture
def lease(client, sql):
    """The lease of a new review: the row that another worker has or left."""
    from app.core import ai_lease

    class Lease:
        def key(self, data):
            [business] = sql("SELECT id FROM businesses ORDER BY id LIMIT 1")
            return ai_lease.new_review_key(business["id"], data["request_id"])

        def hold(self, data, seconds):
            sql("INSERT INTO rate_limit_counters (key, count, expires_at) VALUES (:k, 7, now() + make_interval(secs => :s))",
                k=self.key(data), s=seconds)

        def holders(self, data):
            return [row["count"] for row in sql("SELECT count FROM rate_limit_counters WHERE key = :k", k=self.key(data))]
    return Lease()


def ai_requests(sql):
    from app.core.rate_limit import _key
    [business] = sql("SELECT id FROM businesses")
    return [row["count"] for row in sql("SELECT count FROM rate_limit_counters WHERE key = :k", k=_key("ai", str(business["id"])))]


def usage(sql):
    return [row["reviews"] for row in sql("SELECT reviews FROM monthly_usage")]


# --- One generation ---------------------------------------------------------------------------------


def test_one_generation_for_the_same_review(google, submit, new, waiting, lease, sql):  # noqa: F811
    google.together, data = waiting, new()
    answers = at_once(submit, *[data] * N)
    assert [a.status_code for a in answers] == [201] * N and waiting.is_set()
    assert all(a.json() == answers[0].json() for a in answers) and answers[0].json()["ai_draft"] == GOOD
    assert (len(google.requests), google.sentiments, ai_requests(sql), usage(sql)) == (1, 1, [1], [1])
    assert len(sql("SELECT 1 FROM reviews")) == 1 and lease.holders(data) == []
    # A retry after the answer was lost.
    assert submit(data).json() == answers[0].json() and len(google.requests) == 1


def test_auto_mode_approves_once(google, submit, new, waiting, sql):  # noqa: F811
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    google.together = waiting
    answers = at_once(submit, *[new(rating=5)] * N)
    assert {(a.json()["action_status"], a.json()["final_reply_text"]) for a in answers} == {("APPROVED", GOOD)}
    assert len(google.requests) == 1


@pytest.mark.parametrize("ids", [lambda: [str(uuid4()), str(uuid4())], lambda: [None, None]])
def test_the_same_text_is_not_the_same_review(google, submit, new, sql, ids):  # noqa: F811
    google.together = threading.Barrier(2)  # Neither gets an answer before both have asked
    answers = at_once(submit, *[new(request_id=i) for i in ids()])
    assert [a.status_code for a in answers] == [201, 201] and len({a.json()["id"] for a in answers}) == 2
    assert len(google.requests) == 2 and usage(sql) == [2]


def test_the_same_id_of_another_business_is_another_review(google, api, owner, make_user, body):  # noqa: F811
    google.together, request = threading.Barrier(2), str(uuid4())
    tokens = [owner, make_user("b@example.com")]
    answers = at_once(lambda t: api("POST", "/reviews", t, json=body(t, request_id=request)), *tokens)
    assert [a.status_code for a in answers] == [201, 201] and len({a.json()["id"] for a in answers}) == 2
    assert len(google.requests) == 2


def test_another_text_with_the_same_id_is_refused_without_the_ai(google, submit, new, sql):  # noqa: F811
    google.delay, data = 1.5, new()
    answers = at_once(submit, data, {**data, "text": "Changed"})
    assert sorted(a.status_code for a in answers) == [201, 409] and len(google.requests) == 1
    assert next(a for a in answers if a.status_code == 409).json()["code"] == "REVIEW_ALREADY_SAVED"
    assert len(sql("SELECT 1 FROM reviews")) == 1


def test_the_last_review_of_the_month_is_one_for_all(google, submit, new, waiting, sql):  # noqa: F811
    sql("UPDATE plans SET reviews_limit = 1 WHERE slug = 'starter'")
    google.together = waiting
    assert [a.status_code for a in at_once(submit, *[new()] * N)] == [201] * N
    assert usage(sql) == [1] and submit(new()).status_code == 403 and len(google.requests) == 1


# --- Failures ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("answer,calls", [((400, {}), 1), ((500, {}), 2), (gemini_answer("Thank you for", "MAX_TOKENS"), 2)])
def test_a_failed_draft_is_one_failure(google, submit, new, waiting, sql, api, owner, answer, calls):  # noqa: F811
    google.answers, google.together, data = [answer], waiting, new()
    answers = at_once(submit, *[data] * N)
    assert [(a.status_code, a.json()["ai_status"], a.json()["ai_draft"]) for a in answers] == [(201, "failed", "")] * N
    assert len(google.requests) == calls and len(sql("SELECT 1 FROM reviews")) == 1  # The attempts of one generation
    # A retry gives the saved review; the draft can be asked for.
    assert submit(data).json() == answers[0].json() and len(google.requests) == calls
    google.answers = [gemini_answer()]
    again = api("POST", f"/reviews/{answers[0].json()['id']}/regenerate-ai", owner)
    assert again.json()["ai_draft"] == GOOD


def test_the_fallback_to_openai_is_once_too(openai, gemini, submit, new, waiting):  # noqa: F811
    openai.delay = 1.5
    answers = at_once(submit, *[new()] * N)
    assert [a.json()["ai_engine"] for a in answers] == ["live_openai"] * N
    assert (len(gemini.prompts), len(openai.requests)) == (1, 1)


def test_if_the_first_request_breaks_the_others_save_without_asking_again(client, submit, new, waiting, lease, sql, monkeypatch):  # noqa: F811
    from app.routers import reviews
    calls = []

    async def crash(**_):
        calls.append(1)
        while not waiting.is_set():
            await asyncio.sleep(0.02)
        raise RuntimeError("x")
    monkeypatch.setattr(reviews, "generate_ai_reply", crash)

    def attempt(data):
        try:
            return submit(data)
        except RuntimeError:
            return None
    data = new()
    answers = at_once(attempt, *[data] * N)
    saved = [a for a in answers if a is not None]
    assert len(saved) == N - 1 and len(calls) == 1
    assert {(a.status_code, a.json()["id"], a.json()["ai_status"]) for a in saved} == {(201, saved[0].json()["id"], "failed")}
    assert len(sql("SELECT 1 FROM reviews")) == 1 and usage(sql) == [1] and lease.holders(data) == []


def test_a_retry_after_a_crash_asks_the_ai(client, submit, new, lease, gemini, monkeypatch):
    from app.routers import reviews

    async def crash(**_):
        raise RuntimeError("x")
    data = new()
    with monkeypatch.context() as patch:
        patch.setattr(reviews, "generate_ai_reply", crash)
        with pytest.raises(RuntimeError):
            submit(data)
    assert lease.holders(data) == []
    assert submit(data).json()["ai_status"] == "generated" and len(gemini.prompts) == 1


def test_a_cancelled_request_releases_the_lease(client, new, lease, sql, monkeypatch):
    """The route itself is cancelled while the AI writes."""
    from app.core.database import AsyncSessionLocal
    from app.models.business import Business
    from app.routers import reviews
    from app.schemas.review import ManualReviewCreate
    data = new()
    [business] = sql("SELECT id FROM businesses")

    async def run():
        writing = asyncio.Event()

        async def slow(**_):
            writing.set()
            await asyncio.sleep(60)
        monkeypatch.setattr(reviews, "generate_ai_reply", slow)

        async def no_check(*_):
            pass
        monkeypatch.setattr(reviews, "require_location", no_check)
        monkeypatch.setattr(reviews, "require_room_for_review", no_check)

        async def request():
            async with AsyncSessionLocal() as db:
                own = await db.get(Business, business["id"])
                await reviews.create_review(ManualReviewCreate(**data), None, own, None, db)
        task = asyncio.ensure_future(request())
        await asyncio.wait_for(writing.wait(), 10)
        task.cancel()
        await asyncio.wait([task])
        assert task.cancelled()
        await asyncio.sleep(0.3)
    client.portal.call(run)
    assert lease.holders(data) == [] and sql("SELECT 1 FROM reviews") == []


# --- Other workers and stale leases -----------------------------------------------------------------


@pytest.fixture
def worker(client, google):  # noqa: F811
    """A second process with the same application, database and simulated Gemini. It cannot reach Twilio."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    script = ("import sys, uvicorn\nfrom app.core import whatsapp\nfrom app.main import app\n"
              "def refuse(): raise RuntimeError('no messages in tests')\nwhatsapp._build_client = refuse\n"
              "uvicorn.run(app, host='127.0.0.1', port=int(sys.argv[1]), log_level='warning')")
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(port)], cwd=BACKEND, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env={**os.environ, "GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "test-model", "GEMINI_TIMEOUT_SECONDS": "30"})
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as http:
            for _ in range(240):
                try:
                    http.get("/")
                    break
                except httpx.TransportError:
                    assert process.poll() is None
                    time.sleep(0.25)
            yield http
    finally:
        process.kill()
        process.wait(10)


def test_two_workers_make_one_generation(google, worker, submit, owner, new, lease, sql):  # noqa: F811
    google.delay, data = 3, new()

    def elsewhere(data):
        return worker.post("/api/v1/reviews", json=data, headers={"Authorization": f"Bearer {owner}"})
    answers = at_once(lambda send: send(data), submit, elsewhere, submit, elsewhere)
    assert [a.status_code for a in answers] == [201] * 4, [a.text for a in answers]
    assert all(a.json() == answers[0].json() for a in answers) and answers[0].json()["ai_draft"] == GOOD
    assert (len(google.requests), google.sentiments, ai_requests(sql), usage(sql)) == (1, 1, [1], [1])
    # And each worker alone does ask.
    assert elsewhere(new()).json()["ai_draft"] == GOOD and len(google.requests) == 2


def test_a_worker_that_died_is_replaced_once(google, submit, new, waiting, lease, sql):  # noqa: F811
    google.requests.clear()
    data = new()
    lease.hold(data, 2)
    answers = at_once(submit, *[data] * N)
    assert [a.json()["ai_draft"] for a in answers] == [GOOD] * N and len(google.requests) == 1
    assert len(sql("SELECT 1 FROM reviews")) == 1 and lease.holders(data) == []


def test_waiting_ends_and_the_review_is_saved(gemini, submit, new, waiting, lease, monkeypatch):  # noqa: F811
    from app.core import ai_lease
    data = new()
    lease.hold(data, 600)
    monkeypatch.setattr(ai_lease, "lease_seconds", lambda: 0.5)
    saved = submit(data)
    assert (saved.status_code, saved.json()["ai_status"], gemini.prompts) == (201, "failed", [])
    assert lease.holders(data) == [7]

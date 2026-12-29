"""The reply that AI drafts for a review that was added by hand. No request leaves this computer."""
import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.test_manual_reviews import add, body, owner  # noqa: F401
from tests.test_security_hardening import setting  # noqa: F401


@pytest.fixture
def again(api, owner):  # noqa: F811
    return lambda review: api("POST", f"/reviews/{review['id']}/regenerate-ai", owner)


@pytest.fixture
def while_writing(client, monkeypatch):
    """Runs SQL while the AI writes, as if another request had been faster."""
    from sqlalchemy import text
    from app.core import gemini_client
    from app.core.database import engine

    def run(statement):
        async def generate(prompt, output_type, system):
            async with engine.begin() as connection:
                await connection.execute(text(statement))
            return output_type(reply="Late"), {}
        monkeypatch.setattr(gemini_client, "_generate_structured", generate)
    return run


def test_the_draft_is_saved_with_its_review(api, owner, add, gemini, sql):  # noqa: F811
    saved = add(owner, rating=2, text="Cold soup")
    assert (saved["ai_draft"], saved["ai_status"], saved["ai_engine"]) == ("AI draft 1", "generated", "gemini")
    assert saved["ai_model"] and saved["ai_generated_at"] and saved["reply_stage"] == "WAITING"
    assert "Cold soup" in gemini.prompts[0] and "2/5" in gemini.prompts[0]
    assert api("GET", f"/reviews/{saved['id']}", owner).json() == saved
    row = sql("SELECT r.ai_draft, r.location_id, l.business_id = r.business_id own FROM reviews r JOIN locations l ON l.id = r.location_id")
    assert [tuple(r.values()) for r in row] == [("AI draft 1", saved["location_id"], True)]


def test_a_failure_is_no_draft_and_can_be_repeated(api, owner, add, again, gemini):  # noqa: F811
    gemini.fail = True
    saved = add(owner)
    assert (saved["ai_draft"], saved["ai_status"], saved["ai_engine"], saved["ai_generated_at"]) == ("", "failed", None, None)
    assert api("PUT", f"/reviews/{saved['id']}/action", owner, json={"action": "YES"}).status_code == 400
    refused = again(saved)
    assert (refused.status_code, refused.json()["code"]) == (503, "AI_UNAVAILABLE")
    assert api("GET", f"/reviews/{saved['id']}", owner).json() == saved
    gemini.fail = False
    written = again(saved).json()
    assert (written["id"], written["ai_status"]) == (saved["id"], "generated") and written["ai_draft"].startswith("AI draft")
    assert api("GET", f"/reviews/{saved['id']}", owner).json() == written


def test_google_review_draft_does_not_fall_back_to_openai(gemini, monkeypatch):
    from app.core import ai
    from app.core.config import settings

    gemini.fail = True
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test")
    openai_calls = []
    monkeypatch.setattr(ai, "_build_client", lambda: openai_calls.append(1))

    result = asyncio.run(ai.generate_ai_reply(
        review_text="A generic test review",
        rating=3,
        customer_name="",
        template_fallback=False,
        allow_provider_fallback=False,
    ))

    assert result["status"] == "failed"
    assert openai_calls == []


def test_a_failed_attempt_keeps_the_draft_before(api, owner, add, again, gemini):  # noqa: F811
    saved = add(owner)
    gemini.fail = True
    assert again(saved).status_code == 503
    assert api("GET", f"/reviews/{saved['id']}", owner).json() == saved


@pytest.mark.parametrize("text", ["", "  \n", "\x00"])
def test_an_empty_answer_is_a_failure(owner, add, gemini, text):  # noqa: F811
    gemini.text = text
    assert add(owner)["ai_status"] == "failed"


def test_nothing_is_approved_without_a_draft(owner, add, gemini, sql):  # noqa: F811
    sql("UPDATE locations SET auto_reply_mode = 'Auto'")
    gemini.fail = True
    assert add(owner, rating=5)["reply_stage"] == "WAITING"
    gemini.fail = False
    assert add(owner, rating=5)["reply_stage"] == "APPROVED"


def test_the_first_of_two_drafts_counts(api, owner, add, again, while_writing):  # noqa: F811
    saved = add(owner)
    while_writing("UPDATE reviews SET ai_draft = 'First', ai_generated_at = now()")
    assert again(saved).json()["ai_draft"] == "First"
    assert api("GET", f"/reviews/{saved['id']}", owner).json()["ai_draft"] == "First"


@pytest.mark.parametrize("change", [
    "text = 'Another text'", "rating = 1", "action_status = 'EDITED', user_action = 'EDIT', final_reply_text = 'Mine'",
])
def test_a_draft_for_an_older_state_is_not_saved(api, owner, add, again, while_writing, change):  # noqa: F811
    saved = add(owner)
    while_writing(f"UPDATE reviews SET {change}")
    refused = again(saved)
    assert (refused.status_code, refused.json()["code"]) == (409, "REVIEW_CHANGED")
    assert api("GET", f"/reviews/{saved['id']}", owner).json()["ai_draft"] == saved["ai_draft"]


def test_only_the_owner_can_ask_again(api, owner, add, make_user, gemini):  # noqa: F811
    saved = add(owner)
    assert api("POST", f"/reviews/{saved['id']}/regenerate-ai", make_user("b@example.com")).status_code == 404
    assert len(gemini.prompts) == 1


class LocalGemini(BaseHTTPRequestHandler):
    """Answers in the format of the Gemini API."""
    requests, status = [], 200

    def do_POST(self):
        sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path, sent))
        answer = {"candidates": [{"content": {"role": "model", "parts": [{"text": '{"reply": "From the server"}'}]}, "finishReason": "STOP"}]}
        data = json.dumps(answer if self.status == 200 else {"error": {"code": self.status, "message": "x", "status": "X"}}).encode()
        self.send_response(self.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


@pytest.mark.parametrize("status", [200, 400])
def test_the_real_google_library_is_used_correctly(owner, add, gemini, setting, monkeypatch, status):  # noqa: F811
    """Everything as in production, except that the address is a server in this test."""
    from app.core import gemini_client
    gemini_client._load_genai()  # Takes seconds the first time, which is not what the timeout below is about
    server = HTTPServer(("127.0.0.1", 0), LocalGemini)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(LocalGemini, "requests", [])
    monkeypatch.setattr(LocalGemini, "status", status)
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(gemini_client, "_generate_structured", gemini.original)
    setting(GEMINI_API_KEY="test-key", GEMINI_MODEL="test-model", GEMINI_TIMEOUT_SECONDS=5)
    try:
        saved = add(owner, text="Lovely place")
    finally:
        server.shutdown()
        server.server_close()
    path, sent = next(r for r in LocalGemini.requests if "Lovely place" in str(r[1]) and "Draft a concise" in str(r[1]))
    assert path.endswith("/models/test-model:generateContent")
    assert sent["generationConfig"]["responseMimeType"] == "application/json"
    expected = ("From the server", "generated") if status == 200 else ("", "failed")
    assert (saved["ai_draft"], saved["ai_status"]) == expected

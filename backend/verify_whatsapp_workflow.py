"""Acceptance tests for the WhatsApp YES / EDIT / SKIP review approval workflow.

Runs fully offline: no Twilio API call is ever made. Outbound messages are served by an
``httpx.MockTransport`` and inbound messages are posted to the real FastAPI webhook
router through an in-memory ASGI transport.

    venv\\Scripts\\python.exe verify_whatsapp_workflow.py
    venv\\Scripts\\python.exe verify_whatsapp_workflow.py --postgres

The default runs against an in-memory SQLite database. ``--postgres`` creates and drops
a throwaway database on the configured PostgreSQL server instead.

Covered:
  TEST A  alert -> review_yes  -> APPROVED on the dashboard payload
  TEST B  alert -> review_edit -> prompt -> follow-up text -> EDITED
  TEST C  alert -> review_skip -> SKIPPED
  plus: unknown ButtonPayload, review association, webhook signature validation,
  "no Google API call", and "no secret / phone / review-text leakage in logs".
"""
import argparse
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core import whatsapp as whatsapp_core
from app.core import twilio_security
from app.core.whatsapp import normalize_phone_number
from app.models import (
    Base,
    Business,
    Location,
    Review,
    User,
    UserRole,
    WhatsAppSettings,
    WhatsAppReviewAlert,
)
from app.core.subscription import get_entitlement
from app.routers import reviews as reviews_router
from app.routers import webhooks as webhooks_router

# ---------------------------------------------------------------------------
# Throwaway fixtures. None of these are real credentials or real phone numbers.
# ---------------------------------------------------------------------------
FAKE_SID = "AC" + "0" * 30
FAKE_TOKEN = "faketoken" + "0" * 24
FAKE_CONTENT_SID = "HX" + "0" * 30
SENDER = "+15005550006"
RECIPIENT = "+919876543210"

WEBHOOK_PATH = "/api/v1/webhooks/twilio/whatsapp"
# httpx ASGI transport uses this host, so the signature is computed against it.
WEBHOOK_URL = "http://testserver" + WEBHOOK_PATH

_failures: List[str] = []
_log_records: List[str] = []
_outbound: List[Dict[str, Any]] = []
_confirmations: List[Dict[str, Any]] = []

CUSTOMER = "Dana Whitfield"
REVIEW_TEXT = "The food was cold and nobody answered for twenty minutes."
AI_DRAFT = "We are sorry about your visit and would love to make this right."


def check(label: str, condition: bool) -> None:
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if not condition:
        _failures.append(label)


class CaptureHandler(logging.Handler):
    """Collect rendered log lines so the run can prove nothing sensitive leaked."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            _log_records.append(record.getMessage() % record.args if record.args else record.getMessage())
        except Exception:
            _log_records.append(str(record.msg))


def install_log_capture() -> CaptureHandler:
    handler = CaptureHandler()
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(handler)
    return handler


async def build_sessionmaker(use_postgres: bool):
    """Create an isolated test database and return (sessionmaker, teardown)."""
    if use_postgres:
        base = settings.DATABASE_URL.rsplit("/", 1)[0]
        test_db = "revora_whatsapp_test"
        admin_url = f"{base}/postgres"
        engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
        async with engine.connect() as conn:
            await conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db}" WITH (FORCE)'))
            await conn.execute(text(f'CREATE DATABASE "{test_db}"'))
        await engine.dispose()

        test_engine = create_async_engine(f"{base}/{test_db}")
        teardown_db = True
    else:
        # StaticPool keeps every session on the same in-memory connection.
        test_engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        teardown_db = False

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    maker = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async def teardown() -> None:
        await test_engine.dispose()
        if teardown_db:
            admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
            async with admin_engine.connect() as conn:
                await conn.execute(text(f'DROP DATABASE IF EXISTS "{test_db}" WITH (FORCE)'))
            await admin_engine.dispose()

    return maker, teardown


def mock_twilio_transport():
    """Serve the outbound Messages API locally and record what was sent."""
    def handler(request: httpx.Request) -> httpx.Response:
        _outbound.append({
            "url": str(request.url),
            "form": httpx.QueryParams(request.content.decode()),
        })
        return httpx.Response(201, json={"sid": "SM0123456789", "status": "queued"})

    def factory():
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=5.0)

    return factory


def patch_outbound(sessionmaker, *, content_sid: Optional[str] = FAKE_CONTENT_SID) -> Dict[str, Any]:
    """Point the app at the test DB and a mocked Twilio transport."""
    saved = {
        "sid": settings.TWILIO_ACCOUNT_SID,
        "token": settings.TWILIO_AUTH_TOKEN,
        "number": settings.TWILIO_WHATSAPP_NUMBER,
        "content_sid": settings.TWILIO_CONTENT_SID,
        "validate": settings.TWILIO_WEBHOOK_VALIDATE,
        "builder": whatsapp_core._build_client,
        "sessionmaker": webhooks_router.AsyncSessionLocal,
        "send": webhooks_router.send_whatsapp_alert,
        "url": settings.TWILIO_WEBHOOK_URL,
        "limits": (webhooks_router.enforce, reviews_router.enforce_ai),
    }

    settings.TWILIO_ACCOUNT_SID = FAKE_SID
    settings.TWILIO_AUTH_TOKEN = FAKE_TOKEN
    settings.TWILIO_WHATSAPP_NUMBER = SENDER
    settings.TWILIO_CONTENT_SID = content_sid
    whatsapp_core._build_client = mock_twilio_transport()
    webhooks_router.AsyncSessionLocal = sessionmaker
    settings.TWILIO_WEBHOOK_URL = None

    async def no_limit(*_):
        """The rate limiter needs the real database; pytest covers it."""

    webhooks_router.enforce = reviews_router.enforce_ai = no_limit

    async def record_confirmation(recipient_phone: str, message_body: str, content_variables=None, content_sid=None):
        _confirmations.append({"recipient": recipient_phone, "body": message_body})
        return {
            "status": "sent",
            "provider": "twilio_live",
            "detail": "recorded",
            "sid": "SM_CONFIRM",
            "recipient": normalize_phone_number(recipient_phone),
        }

    webhooks_router.send_whatsapp_alert = record_confirmation

    def restore() -> None:
        settings.TWILIO_ACCOUNT_SID = saved["sid"]
        settings.TWILIO_AUTH_TOKEN = saved["token"]
        settings.TWILIO_WHATSAPP_NUMBER = saved["number"]
        settings.TWILIO_CONTENT_SID = saved["content_sid"]
        settings.TWILIO_WEBHOOK_VALIDATE = saved["validate"]
        whatsapp_core._build_client = saved["builder"]
        webhooks_router.AsyncSessionLocal = saved["sessionmaker"]
        webhooks_router.send_whatsapp_alert = saved["send"]
        settings.TWILIO_WEBHOOK_URL = saved["url"]
        webhooks_router.enforce, reviews_router.enforce_ai = saved["limits"]

    return {"restore": restore}


def sign(form: Dict[str, str], url: str = WEBHOOK_URL, token: str = FAKE_TOKEN) -> str:
    return twilio_security.compute_twilio_signature(url, form, token)


async def post_webhook(client: httpx.AsyncClient, form: Dict[str, str], *, valid: bool = True):
    form = {"MessageSid": f"SM_{uuid.uuid4().hex}", **form}  # Twilio always sends one
    signature = sign(form) if valid else "not-a-real-signature"
    return await client.post(
        WEBHOOK_PATH,
        data=form,
        headers={"X-Twilio-Signature": signature},
    )
async def seed(sessionmaker) -> Dict[str, Any]:
    """Create a user, business, location and WhatsApp settings row."""
    async with sessionmaker() as db:
        user = User(
            email="wa-flow@example.com",
            hashed_password="not-a-real-hash",
            full_name="Ravi Owner",
            phone=RECIPIENT,
            trial_ends_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        db.add(user)
        await db.flush()

        business = Business(
            name="Kumar Coffee House",
            category="Cafe",
            user_id=user.id,
        )
        db.add(business)
        await db.flush()

        location = Location(
            name="Kumar Coffee House - Indiranagar",
            address="12th Main, Indiranagar",
            city="Bengaluru",
            country="India",
            business_id=business.id,
        )
        db.add(location)
        db.add(WhatsAppSettings(business_id=business.id, phone_number=RECIPIENT))
        await db.commit()

        return {"user": user, "business": business, "location": location}


async def amake_review(sessionmaker, location_id: int, business_id: int, text_value: str) -> Review:
    async with sessionmaker() as db:
        review = Review(
            reviewer_name=CUSTOMER,
            avatar_initials="DW",
            rating=1,
            text=text_value,
            review_date="2 days ago",
            sentiment="Negative",
            ai_draft=AI_DRAFT,
            user_action="Pending",
            reply_status="Waiting",
            action_status="WAITING",
            google_posting_status="NOT_CONNECTED",
            location_id=location_id,
            business_id=business_id,
        )
        db.add(review)
        await db.commit()
        await db.refresh(review)
        db.expunge(review)
        return review


async def open_alert(sessionmaker, review_id: int, business_id: int, sid: str = "SM0123456789") -> WhatsAppReviewAlert:
    """Create the OPEN alert row that ``create_review`` would create."""
    async with sessionmaker() as db:
        alert = WhatsAppReviewAlert(
            review_id=review_id,
            business_id=business_id,
            recipient_phone=RECIPIENT,
            alert_state="OPEN",
            twilio_message_sid=sid,
            sent_at=datetime.now(timezone.utc),
        )
        db.add(alert)
        await db.commit()
        await db.refresh(alert)
        db.expunge(alert)
        return alert


async def load_review(sessionmaker, review_id: int) -> Optional[Review]:
    """Load a review detached from the session, with `location` eager loaded."""
    async with sessionmaker() as db:
        result = await db.execute(
            select(Review).options(selectinload(Review.location)).where(Review.id == review_id)
        )
        review = result.scalars().first()
        if review is not None:
            db.expunge(review)
        return review


async def count_alerts(sessionmaker, state: Optional[str] = None) -> int:
    async with sessionmaker() as db:
        result = await db.execute(
            text("SELECT COUNT(*) FROM whatsapp_review_alerts"
                 + (" WHERE alert_state = :state" if state else "")),
            {"state": state} if state else {},
        )
        return int(result.scalar())
async def test_outbound_alert(sessionmaker, business_id: int, location_id: int) -> Review:
    """Drive the real ``create_review`` so the outbound template payload is verified."""
    async def fake_reply(**kwargs):
        return {"reply": AI_DRAFT, "engine": "gemini", "model": "test-model",
                "tone": "Warm", "status": "ok"}

    async def fake_sentiment(**kwargs):
        from app.core.gemini_client import SentimentResult
        return SentimentResult(
            sentiment="Negative", score=0.9, confidence=0.9,
            source="rating", model="test-model", status="generated",
        )

    saved = (reviews_router.generate_ai_reply, reviews_router.analyze_review_sentiment)
    reviews_router.generate_ai_reply = fake_reply
    reviews_router.analyze_review_sentiment = fake_sentiment
    try:
        async with sessionmaker() as db:
            # businesses must be eager loaded: create_review reads it synchronously.
            user_result = await db.execute(
                select(User).options(selectinload(User.businesses))
            )
            user = user_result.scalars().first()
            req = reviews_router.CreateManualReviewRequest(
                location_id=location_id,
                reviewer_name=CUSTOMER,
                rating=1,
                text=REVIEW_TEXT,
            )
            created = await reviews_router.create_review(req, user, await get_entitlement(db, user), db)
            review_id = created.id
    finally:
        reviews_router.generate_ai_reply, reviews_router.analyze_review_sentiment = saved

    form = _outbound[-1]["form"] if _outbound else None
    check("TEST A: outbound alert used the configured ContentSid",
          form is not None and form.get("ContentSid") == FAKE_CONTENT_SID)
    check("TEST A: outbound alert targets whatsapp: E.164",
          form is not None and form.get("To") == f"whatsapp:{RECIPIENT}")
    variables = form.get("ContentVariables", "{}") if form is not None else "{}"
    check("TEST A: all five template variables were sent",
          all(key in variables for key in ("1", "2", "3", "4", "5")))
    check("TEST A: variable 1 carries the location", "Indiranagar" in variables)
    # The visible message must carry no internal identifier. Check that each
    # variable maps to the business data it is supposed to carry, and that no
    # variable is an id. Comparing against the whole encoded string would give a
    # false positive, because the rating "1" matches a review id of "1".
    import json as _json
    try:
        parsed = _json.loads(form.get("ContentVariables", "{}")) if form is not None else {}
    except ValueError:
        parsed = {}
    check("TEST A: the template received exactly the five declared variables",
          set(parsed) == {"1", "2", "3", "4", "5"})
    check("TEST A: variable 2 is the customer name", parsed.get("2") == CUSTOMER)
    check("TEST A: variable 3 is the rating", parsed.get("3") == "1")
    check("TEST A: variable 4 is the review text", parsed.get("4") == REVIEW_TEXT)
    check("TEST A: variable 5 is the Gemini draft", parsed.get("5") == AI_DRAFT)
    # An internal id would appear as a bare number; the only bare number here is the
    # rating, which is legitimate user-facing data.
    bare_numbers = {
        value.strip() for value in parsed.values() if value.strip().isdigit()
    }
    check("TEST A: no internal review id is in the outbound message",
          bare_numbers <= {"1", str(req.rating)})
    check("TEST A: free-form Body is not sent when a template is configured",
          form is not None and form.get("Body") is None)
    check("TEST A: an alert row correlates the alert to the review",
          await count_alerts(sessionmaker, "OPEN") == 1)

    created_review = await load_review(sessionmaker, review_id)
    check("TEST A: a new review starts WAITING",
          created_review is not None and created_review.action_status == "WAITING")
    check("TEST A: a new review starts NOT_CONNECTED for Google",
          created_review is not None and created_review.google_posting_status == "NOT_CONNECTED")
    return created_review
async def test_a_yes(client, sessionmaker, business_id: int, location_id: int):
    review = await test_outbound_alert(sessionmaker, business_id, location_id)
    _confirmations.clear()

    response = await post_webhook(client, {
        "From": f"whatsapp:{RECIPIENT}",
        "To": f"whatsapp:{SENDER}",
        "Body": "",
        "ButtonPayload": "review_yes",
        "ButtonText": "YES",
        "MessageSid": "SM_INBOUND_1",
    })
    check("TEST A: webhook returns a successful response", response.status_code == 200)

    updated = await load_review(sessionmaker, review.id)
    check("TEST A: dashboard payload reports APPROVED",
          reviews_router.map_review_to_response(updated).action_status == "APPROVED")
    check("TEST A: user_action is YES", updated.user_action == "YES")
    check("TEST A: whatsapp_action is YES", updated.whatsapp_action == "YES")
    check("TEST A: the Gemini draft is preserved as the approved reply",
          updated.final_reply_text == AI_DRAFT)
    check("TEST A: Google posting is NOT_CONNECTED, never POSTED",
          updated.google_posting_status == "NOT_CONNECTED")
    check("TEST A: the alert was consumed",
          await count_alerts(sessionmaker, "CONSUMED_YES") == 1)
    check("TEST A: a confirmation was sent back", len(_confirmations) == 1)
    return updated


async def test_b_edit(client, sessionmaker, business_id: int, location_id: int):
    review = await amake_review(sessionmaker, location_id, business_id, REVIEW_TEXT + " #edit")
    await open_alert(sessionmaker, review.id, business_id)
    _confirmations.clear()

    response = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}",
        "ButtonPayload": "review_edit", "ButtonText": "EDIT",
    })
    check("TEST B: edit webhook returns 200", response.status_code == 200)

    editing = await load_review(sessionmaker, review.id)
    check("TEST B: status becomes EDITING", editing.action_status == "EDITING")
    check("TEST B: user_action is EDIT", editing.user_action == "EDIT")
    check("TEST B: the conversation is remembered as EDITING",
          await count_alerts(sessionmaker, "EDITING") == 1)
    check("TEST B: Revora asked for the edited reply",
          bool(_confirmations) and "reply" in _confirmations[-1]["body"].lower())

    _confirmations.clear()
    follow_up = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}",
        "Body": "Thanks for letting us know - we have spoken to the shift manager.",
    })
    check("TEST B: the follow-up message returns 200", follow_up.status_code == 200)

    edited = await load_review(sessionmaker, review.id)
    check("TEST B: status becomes EDITED", edited.action_status == "EDITED")
    check("TEST B: the user's text was stored as the reply",
          (edited.final_reply_text or "").startswith("Thanks for letting us know"))
    check("TEST B: the edited reply is exposed to the dashboard",
          reviews_router.map_review_to_response(edited).edited_reply == edited.final_reply_text)
    check("TEST B: Google posting is still NOT_CONNECTED",
          edited.google_posting_status == "NOT_CONNECTED")
    check("TEST B: the alert was consumed",
          await count_alerts(sessionmaker, "CONSUMED_EDIT") == 1)
    return edited


async def test_c_skip(client, sessionmaker, business_id: int, location_id: int):
    review = await amake_review(sessionmaker, location_id, business_id, REVIEW_TEXT + " #skip")
    await open_alert(sessionmaker, review.id, business_id)
    _confirmations.clear()

    response = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}",
        "ButtonPayload": "review_skip", "ButtonText": "SKIP",
    })
    check("TEST C: skip webhook returns 200", response.status_code == 200)

    skipped = await load_review(sessionmaker, review.id)
    check("TEST C: dashboard payload reports SKIPPED",
          reviews_router.map_review_to_response(skipped).action_status == "SKIPPED")
    check("TEST C: user_action is SKIP", skipped.user_action == "SKIP")
    check("TEST C: no final reply is stored", skipped.final_reply_text is None)
    check("TEST C: Google posting is NOT_CONNECTED", skipped.google_posting_status == "NOT_CONNECTED")
    check("TEST C: a confirmation was sent back", len(_confirmations) == 1)
    return skipped


async def test_edge_cases(client, sessionmaker, business_id: int, location_id: int):
    """Unknown payloads, signature validation, association and replay safety."""
    review = await amake_review(sessionmaker, location_id, business_id, REVIEW_TEXT + " #unknown")
    await open_alert(sessionmaker, review.id, business_id)
    before = await count_alerts(sessionmaker)

    response = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}",
        "ButtonPayload": "review_delete_everything", "ButtonText": "Nuke", "Body": "Nuke",
    })
    check("unknown ButtonPayload still returns 200", response.status_code == 200)
    unchanged = await load_review(sessionmaker, review.id)
    check("unknown ButtonPayload leaves the review WAITING",
          unchanged.action_status == "WAITING" and unchanged.user_action == "Pending")
    check("unknown ButtonPayload creates no extra alert",
          await count_alerts(sessionmaker) == before)
    check("unknown ButtonPayload is not stored as an edited reply",
          unchanged.final_reply_text is None)

    bad = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}", "ButtonPayload": "review_yes",
    }, valid=False)
    check("an invalid X-Twilio-Signature is rejected with 403", bad.status_code == 403)
    still_waiting = await load_review(sessionmaker, review.id)
    check("a rejected webhook changes nothing", still_waiting.action_status == "WAITING")

    good = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}", "ButtonPayload": "review_yes",
    })
    check("a correctly signed webhook is accepted", good.status_code == 200)
    approved = await load_review(sessionmaker, review.id)
    check("the signed YES was applied", approved.action_status == "APPROVED")

    # Review association: two open alerts; the button acts on the alert it belongs to.
    first = await amake_review(sessionmaker, location_id, business_id, REVIEW_TEXT + " #first")
    second = await amake_review(sessionmaker, location_id, business_id, REVIEW_TEXT + " #second")
    await open_alert(sessionmaker, first.id, business_id, "SM_FIRST")
    await open_alert(sessionmaker, second.id, business_id, "SM_SECOND")

    await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}", "ButtonPayload": "review_skip",
    })
    undecided = [await load_review(sessionmaker, r.id) for r in (first, second)]
    check("without a reference, nothing is guessed between two alerts",
          all(r.action_status == "WAITING" for r in undecided))

    await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}", "ButtonPayload": "review_skip",
        "OriginalRepliedMessageSid": "SM_SECOND",
    })
    acted = await load_review(sessionmaker, second.id)
    untouched = await load_review(sessionmaker, first.id)
    check("the alert whose button was pressed gets the action",
          acted.action_status == "SKIPPED")
    check("the other review is untouched",
          untouched.action_status == "WAITING" and untouched.user_action == "Pending")

    replay = await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}", "ButtonPayload": "review_yes",
        "OriginalRepliedMessageSid": "SM_SECOND",
    })
    check("a replayed button press returns 200", replay.status_code == 200)
    replayed = await load_review(sessionmaker, second.id)
    check("a replayed button press does not change the review again",
          replayed.action_status == "SKIPPED" and replayed.user_action == "SKIP")

    orphan = await amake_review(sessionmaker, location_id, business_id, REVIEW_TEXT + " #orphan")
    await open_alert(sessionmaker, orphan.id, business_id)
    await post_webhook(client, {
        "From": RECIPIENT, "To": f"whatsapp:{SENDER}", "Body": "just chatting",
    })
    untouched_orphan = await load_review(sessionmaker, orphan.id)
    check("free text with no EDITING alert does not edit any review",
          untouched_orphan.action_status == "WAITING"
          and untouched_orphan.final_reply_text is None)

    stranger = await post_webhook(client, {
        "From": "+447700900999", "To": f"whatsapp:{SENDER}", "ButtonPayload": "review_yes",
    })
    check("an unknown sender returns 200 without error", stranger.status_code == 200)


async def test_auto_mode_approval(sessionmaker, business_id: int, location_id: int):
    """Auto mode records a LOCAL approval only.

    Google Business Profile posting is not implemented, so an auto-approved review
    must never claim the reply was published. This guards the regression where
    create_review marked such reviews as reply_status="Posted" while nothing was
    ever sent to Google.
    """

    async def fake_reply(**kwargs):
        return {"reply": AI_DRAFT, "engine": "gemini", "model": "test-model",
                "tone": "Warm", "status": "ok"}

    async def fake_sentiment(**kwargs):
        from app.core.gemini_client import SentimentResult
        return SentimentResult(
            sentiment="Positive", score=0.9, confidence=0.9,
            source="rating", model="test-model", status="generated",
        )

    async with sessionmaker() as db:
        location = await db.get(Location, location_id)
        previous_mode = location.auto_reply_mode
        location.auto_reply_mode = "Auto"
        await db.commit()

    saved = (reviews_router.generate_ai_reply, reviews_router.analyze_review_sentiment)
    reviews_router.generate_ai_reply = fake_reply
    reviews_router.analyze_review_sentiment = fake_sentiment
    try:
        async with sessionmaker() as db:
            user_result = await db.execute(
                select(User).options(selectinload(User.businesses))
            )
            user = user_result.scalars().first()
            req = reviews_router.CreateManualReviewRequest(
                location_id=location_id,
                reviewer_name=CUSTOMER,
                rating=5,
                text=REVIEW_TEXT,
            )
            created = await reviews_router.create_review(req, user, await get_entitlement(db, user), db)
            review_id = created.id
    finally:
        reviews_router.generate_ai_reply, reviews_router.analyze_review_sentiment = saved

    review = await load_review(sessionmaker, review_id)
    check("AUTO: the AI draft was still generated and stored", review.ai_draft == AI_DRAFT)
    check("AUTO: the review is locally approved",
          review.user_action == "YES" and review.action_status == "APPROVED")
    check("AUTO: reply_status is Approved, never Posted", review.reply_status == "Approved")
    check("AUTO: reply_status does not claim a Google post", review.reply_status != "Posted")
    check("AUTO: google_posting_status stays NOT_CONNECTED",
          review.google_posting_status == "NOT_CONNECTED")
    check("AUTO: the approved draft became the final reply",
          review.final_reply_text == AI_DRAFT)

    # A low rating on the same Auto location must not auto-approve.
    saved = (reviews_router.generate_ai_reply, reviews_router.analyze_review_sentiment)
    reviews_router.generate_ai_reply = fake_reply
    reviews_router.analyze_review_sentiment = fake_sentiment
    try:
        async with sessionmaker() as db:
            user_result = await db.execute(
                select(User).options(selectinload(User.businesses))
            )
            user = user_result.scalars().first()
            low_req = reviews_router.CreateManualReviewRequest(
                location_id=location_id,
                reviewer_name=CUSTOMER,
                rating=2,
                text=REVIEW_TEXT,
            )
            low_created = await reviews_router.create_review(low_req, user, await get_entitlement(db, user), db)
            low_id = low_created.id
    finally:
        reviews_router.generate_ai_reply, reviews_router.analyze_review_sentiment = saved

    low = await load_review(sessionmaker, low_id)
    check("AUTO: a low rating still waits for a human decision",
          low.user_action == "Pending" and low.action_status == "WAITING"
          and low.reply_status == "Waiting" and low.final_reply_text is None)

    async with sessionmaker() as db:
        location = await db.get(Location, location_id)
        location.auto_reply_mode = previous_mode
        await db.commit()


def test_no_google_call():
    """No module may talk to a Google Business Profile API, or write POSTED."""
    from app.core import whatsapp_workflow
    from app.routers import webhooks

    sources = {
        "workflow": open(whatsapp_workflow.__file__, encoding="utf-8").read(),
        "webhook": open(webhooks.__file__, encoding="utf-8").read(),
    }
    for name, source in sources.items():
        check(f"the {name} never assigns google_posting_status = POSTED",
              'google_posting_status = "POSTED"' not in source)
        check(f"the {name} makes no Google API call",
              "googleapis" not in source and "google_business" not in source.lower())
        check(f"the {name} never logs the auth token", "TWILIO_AUTH_TOKEN" not in source)
    check("POSTED appears only as a status literal in the schemas",
          '"POSTED"' not in sources["workflow"])


def test_no_secret_leakage():
    """The run must not have logged secrets, full numbers or message content."""
    joined = " | ".join(_log_records)
    check("logs were produced during the run", len(_log_records) > 0)
    check("no auth token in the logs", FAKE_TOKEN not in joined)
    check("no account sid in the logs", FAKE_SID not in joined)
    check("no content sid in the logs", FAKE_CONTENT_SID not in joined)
    check("no full recipient number in the logs",
          RECIPIENT not in joined and "9876543210" not in joined)
    check("no review text in the logs", REVIEW_TEXT[:40] not in joined)
    check("no customer name in the logs", CUSTOMER not in joined)
    check("no edited reply text in the logs", "shift manager" not in joined)


async def run(postgres: bool) -> int:
    from fastapi import FastAPI

    capture = install_log_capture()
    sessionmaker, teardown = await build_sessionmaker(postgres)
    patch = patch_outbound(sessionmaker)
    settings.TWILIO_WEBHOOK_VALIDATE = True

    app = FastAPI()
    app.include_router(webhooks_router.router, prefix="/api/v1")

    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            seeded = await seed(sessionmaker)
            business_id = seeded["business"].id
            location_id = seeded["location"].id

            print("\n--- TEST A: YES ---")
            await test_a_yes(client, sessionmaker, business_id, location_id)
            print("\n--- TEST B: EDIT ---")
            await test_b_edit(client, sessionmaker, business_id, location_id)
            print("\n--- TEST C: SKIP ---")
            await test_c_skip(client, sessionmaker, business_id, location_id)
            print("\n--- Edge cases, association and replay safety ---")
            await test_edge_cases(client, sessionmaker, business_id, location_id)
            print("\n--- Auto mode approval (no Google posting) ---")
            await test_auto_mode_approval(sessionmaker, business_id, location_id)
    finally:
        patch["restore"]()
        logging.getLogger().removeHandler(capture)
        await teardown()

    print("\n--- No Google API call ---")
    test_no_google_call()
    print("\n--- No secret leakage ---")
    test_no_secret_leakage()

    if _failures:
        print(f"\n{len(_failures)} WhatsApp workflow check(s) FAILED:")
        for failure in _failures:
            print(f"  - {failure}")
        return 1
    print("\nAll WhatsApp workflow checks passed; no Twilio API call was made.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="WhatsApp YES/EDIT/SKIP workflow tests")
    parser.add_argument(
        "--postgres",
        action="store_true",
        help="run against a throwaway database on the configured PostgreSQL server",
    )
    args = parser.parse_args()
    return asyncio.run(run(args.postgres))


if __name__ == "__main__":
    raise SystemExit(main())
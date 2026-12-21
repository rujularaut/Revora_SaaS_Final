"""Offline verification for the Twilio WhatsApp alert dispatcher.

Run from backend/ with the project's virtual environment:

    venv\\Scripts\\python.exe verify_whatsapp.py

Every HTTP interaction is served by ``httpx.MockTransport``, so this verifier never
contacts Twilio and needs no credentials. It only ever uses throwaway fake values,
and it asserts that no secret or full phone number is written to the logs.
"""

import asyncio
from types import SimpleNamespace

from fastapi import HTTPException
import logging

import httpx

from app.core import whatsapp
from app.core.config import settings
from app.routers import settings as settings_router


_failures = []
_log_records = []

# Throwaway values used only for the mocked transport. Never real credentials.
FAKE_SID = "AC" + "0" * 30
FAKE_TOKEN = "faketoken" + "0" * 24
SENDER = "+15005550006"
RECIPIENT = "+919876543210"
BODY = "offline review alert body that must never be logged"


def check(label, condition):
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if not condition:
        _failures.append(label)


class CaptureHandler(logging.Handler):
    """Collect formatted log output so tests can prove nothing sensitive leaks."""

    def emit(self, record):
        try:
            _log_records.append(record.getMessage() % record.args if record.args else record.getMessage())
        except Exception:
            _log_records.append(str(record.msg))


def use_transport(handler):
    """Point the dispatcher at an offline mocked HTTP transport."""

    def factory():
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), timeout=5.0)

    whatsapp._build_client = factory


def form_of(request):
    return httpx.QueryParams(request.content.decode())


async def main():
    original_config = (
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
        settings.TWILIO_WHATSAPP_NUMBER,
        settings.TWILIO_CONTENT_SID,
        settings.TWILIO_MESSAGING_SERVICE_SID,
    )
    original_builder = whatsapp._build_client
    wa_logger = logging.getLogger("app.core.whatsapp")
    wa_logger.setLevel(logging.DEBUG)
    capture = CaptureHandler()
    wa_logger.addHandler(capture)

    requests = []

    try:
        # --- 1. phone normalization / validation (no network) ---
        check("valid E.164 is accepted unchanged", whatsapp.normalize_phone_number(RECIPIENT) == RECIPIENT)
        check("spaces and dashes are normalized", whatsapp.normalize_phone_number("+91 98765-43210") == RECIPIENT)
        check("parentheses are normalized", whatsapp.normalize_phone_number("(91) 98765 43210") == RECIPIENT)
        check("whatsapp: prefix is handled", whatsapp.normalize_phone_number("whatsapp:+919876543210") == RECIPIENT)
        check("leading 00 prefix becomes +", whatsapp.normalize_phone_number("0091 98765 43210") == RECIPIENT)
        check("placeholder number is rejected", whatsapp.normalize_phone_number("+91 98xxx 12345") is None)
        check("text is rejected", whatsapp.normalize_phone_number("not-a-number") is None)
        check("empty input is rejected", whatsapp.normalize_phone_number("") is None)
        check("None input is rejected", whatsapp.normalize_phone_number(None) is None)
        check("too-short number is rejected", whatsapp.normalize_phone_number("+9198765") is None)
        check("over-long number is rejected", whatsapp.normalize_phone_number("+91987654321000000000") is None)
        check("zero country-code digit is rejected", whatsapp.normalize_phone_number("+09876543210") is None)
        masked = whatsapp.mask_phone(RECIPIENT)
        check("mask keeps at most the last two digits", masked.endswith("10") and "98765432" not in masked)

        # --- 2. missing credentials -> simulator warning, never a success ---
        settings.TWILIO_ACCOUNT_SID = None
        settings.TWILIO_AUTH_TOKEN = None
        settings.TWILIO_WHATSAPP_NUMBER = SENDER
        settings.TWILIO_CONTENT_SID = None
        settings.TWILIO_MESSAGING_SERVICE_SID = None

        def unreachable(request):
            requests.append(request)
            raise AssertionError("no HTTP request expected while Twilio is unconfigured")

        use_transport(unreachable)
        simulated = await whatsapp.send_whatsapp_alert(RECIPIENT, BODY)
        check("missing credentials report a simulator warning", simulated["status"] == "warning")
        check("simulator result is never reported as sent", simulated["status"] != "sent")
        check("simulator provider is identified", simulated["provider"] == "simulator_fallback")
        check(
            "simulator result keeps the full result contract",
            set(simulated) == {"status", "provider", "detail", "sid", "recipient"},
        )
        check("simulator makes no HTTP request", requests == [])

        # --- 3. mocked Twilio success with free-form sandbox body ---
        settings.TWILIO_ACCOUNT_SID = FAKE_SID
        settings.TWILIO_AUTH_TOKEN = FAKE_TOKEN
        requests.clear()
        captured = {}

        def ok(request):
            requests.append(request)
            captured["url"] = str(request.url)
            captured["form"] = form_of(request)
            return httpx.Response(201, json={"sid": "SM0123456789", "status": "queued"})

        use_transport(ok)
        sent = await whatsapp.send_whatsapp_alert("whatsapp:+91 98765 43210", BODY)
        form = captured.get("form")
        check("successful Twilio response reports a send", sent["status"] == "sent")
        check("successful send returns the provider sid", sent["sid"] == "SM0123456789")
        check("successful send returns the normalized E.164 recipient", sent["recipient"] == RECIPIENT)
        check("successful send uses the twilio_live provider", sent["provider"] == "twilio_live")
        check("exactly one request is made", len(requests) == 1)
        check("request targets the configured account", FAKE_SID in captured.get("url", ""))
        check("To keeps the whatsapp: prefix", form.get("To") == f"whatsapp:{RECIPIENT}")
        check("From keeps the whatsapp: prefix", form.get("From") == f"whatsapp:{SENDER}")
        check("free-form Body is used without a ContentSid", form.get("Body") == BODY)
        check("no ContentSid is invented", form.get("ContentSid") is None)
        check("no ContentVariables are invented", form.get("ContentVariables") is None)

        # --- 4. optional ContentSid is only used when configured ---
        settings.TWILIO_CONTENT_SID = "HX0123456789"
        requests.clear()
        use_transport(ok)
        templated = await whatsapp.send_whatsapp_alert(RECIPIENT, BODY)
        form = captured.get("form")
        check("configured ContentSid is sent", form.get("ContentSid") == "HX0123456789")
        check("ContentVariables are not invented for an unknown template", form.get("ContentVariables") is None)
        check("free-form Body is dropped when a template is configured", form.get("Body") is None)
        check("templated send still reports success", templated["status"] == "sent")

        # --- 5. optional Messaging Service replaces the sender number ---
        settings.TWILIO_CONTENT_SID = None
        settings.TWILIO_MESSAGING_SERVICE_SID = "MG0123456789"
        requests.clear()
        use_transport(ok)
        await whatsapp.send_whatsapp_alert(RECIPIENT, BODY)
        form = captured.get("form")
        check(
            "configured Messaging Service is used",
            form.get("MessagingServiceSid") == "MG0123456789",
        )
        check("From is omitted when a Messaging Service is used", form.get("From") is None)
        settings.TWILIO_MESSAGING_SERVICE_SID = None
        settings.TWILIO_WHATSAPP_NUMBER = SENDER

        # --- 6. Twilio 21211 -> error, single request ---
        requests.clear()

        def err_21211(request):
            requests.append(request)
            return httpx.Response(
                400,
                json={"code": 21211, "message": "The 'To' number is not a valid phone number."},
            )

        use_transport(err_21211)
        invalid = await whatsapp.send_whatsapp_alert(RECIPIENT, BODY)
        check("21211 maps to an error result", invalid["status"] == "error")
        check("21211 detail names the invalid number", "21211" in invalid["detail"])
        check("21211 detail keeps the result contract", set(invalid) == {"status", "provider", "detail", "sid", "recipient"})
        check("21211 triggers exactly one request", len(requests) == 1)

        # --- 7. Twilio 21654 (24-hour window) -> error, no SMS downgrade ---
        requests.clear()

        def err_21654(request):
            requests.append(request)
            return httpx.Response(400, json={"code": 21654, "message": "ContentSid required"})

        use_transport(err_21654)
        window = await whatsapp.send_whatsapp_alert(RECIPIENT, BODY)
        check("21654 maps to an error result", window["status"] == "error")
        check(
            "21654 explains the approved-template / 24-hour requirement",
            "approved" in window["detail"] and "24-hour" in window["detail"],
        )
        check("21654 never advertises the hardcoded sandbox number", "+14155238886" not in window["detail"])
        check("21654 names the configured sender instead", SENDER in window["detail"])
        check("21654 stays on the WhatsApp provider", window["provider"] == "twilio_live")
        check("21654 does not fall back to SMS", "sms" not in window["provider"].lower())
        check("21654 attempts exactly one request", len(requests) == 1)
        check(
            "21654 retry never strips the whatsapp: prefix",
            form_of(requests[0]).get("To") == f"whatsapp:{RECIPIENT}",
        )

        # --- 8. transport failure and rejected recipients ---
        def boom(request):
            raise httpx.ConnectError("offline", request=request)

        use_transport(boom)
        broke = await whatsapp.send_whatsapp_alert(RECIPIENT, BODY)
        check("transport failure is reported, not raised", broke["status"] == "error")

        requests.clear()
        use_transport(unreachable)
        rejected = await whatsapp.send_whatsapp_alert("+91 98xxx 12345", BODY)
        check("placeholder recipient is rejected before sending", rejected["status"] == "error")
        check("rejected recipient makes no HTTP request", requests == [])
        check("rejected recipient has no sid", rejected["sid"] is None)

        # --- 9. settings test endpoint (success and failure paths) ---
        settings.TWILIO_ACCOUNT_SID = FAKE_SID
        settings.TWILIO_AUTH_TOKEN = FAKE_TOKEN
        settings.TWILIO_WHATSAPP_NUMBER = SENDER
        settings.TWILIO_CONTENT_SID = None
        settings.TWILIO_MESSAGING_SERVICE_SID = None
        requests.clear()
        use_transport(ok)

        # The endpoint only messages the caller's own numbers and is rate limited in the
        # database; both are covered by tests/. Here: an owner of RECIPIENT, no limit.
        async def no_limit(*_):
            return None

        class NoSavedNumbers:
            async def execute(self, _):
                return SimpleNamespace(scalars=lambda: [])

        settings_router.enforce = no_limit
        settings.WHATSAPP_NOTIFICATIONS_ENABLED = True  # Every request goes to the mock above
        owner = SimpleNamespace(id=1, phone=RECIPIENT, businesses=[])
        no_saved = NoSavedNumbers()

        test_request = settings_router.WhatsAppTestRequest(
            phone_number="+91 98765 43210",
            sample_text="endpoint body that must never be logged",
        )
        api_ok = await settings_router.send_test_whatsapp(test_request, owner, no_saved)
        check(
            "test endpoint keeps the frontend response keys",
            {"success", "message", "phone", "status"} <= set(api_ok),
        )
        check("test endpoint succeeds only for a real send", api_ok["success"] is True)
        check("test endpoint reports the sender status", api_ok["status"] == "sent")
        check(
            "test endpoint never claims an unconfirmed delivery",
            "delivered" not in str(api_ok["status"]).lower()
            and "delivered" not in str(api_ok["message"]).lower(),
        )
        check("test endpoint additionally returns provider/sid/detail", {"provider", "sid", "detail"} <= set(api_ok))
        check("test endpoint echoes the normalized recipient", api_ok["phone"] == RECIPIENT)

        settings.TWILIO_ACCOUNT_SID = None
        settings.TWILIO_AUTH_TOKEN = None
        api_simulated = await settings_router.send_test_whatsapp(test_request, owner, no_saved)
        check("test endpoint fails on the simulator path", api_simulated["success"] is False)
        check("test endpoint reports the simulator status", api_simulated["status"] == "warning")

        settings.TWILIO_ACCOUNT_SID = FAKE_SID
        settings.TWILIO_AUTH_TOKEN = FAKE_TOKEN
        use_transport(err_21211)
        api_invalid = await settings_router.send_test_whatsapp(test_request, owner, no_saved)
        check("test endpoint fails on provider errors", api_invalid["success"] is False)
        check("test endpoint reports the provider error status", api_invalid["status"] == "error")
        check("test endpoint does not expose the provider detail", "21211" not in str(api_invalid))

        rejected_request = settings_router.WhatsAppTestRequest(phone_number="+91 98xxx 12345")
        try:
            await settings_router.send_test_whatsapp(rejected_request, owner, no_saved)
            rejected_status = None
        except HTTPException as exc:
            rejected_status = exc.status_code
        check("test endpoint refuses a number that is not the caller's", rejected_status == 400)

        # --- 10. logging hygiene ---
        joined = " | ".join(_log_records)
        check("the dispatcher produced log records", len(_log_records) > 0)
        check("logs never contain the full recipient number", RECIPIENT not in joined and "9876543210" not in joined)
        check(
            "logs never contain a message body",
            BODY not in joined and "endpoint body that must never be logged" not in joined,
        )
        check("logs never contain the auth token", FAKE_TOKEN not in joined)
        check("logs never contain the account sid", FAKE_SID not in joined)
        check("logs never contain a content sid", "HX0123456789" not in joined)
        check("logs never contain a messaging service sid", "MG0123456789" not in joined)
        check(
            "logs still record the dispatch outcome",
            any("alert" in record.lower() for record in _log_records),
        )

        # --- 11. source-level regressions ---
        with open(whatsapp.__file__, encoding="utf-8") as source_file:
            source = source_file.read()
        code_only = "\n".join(
            line for line in source.splitlines() if not line.lstrip().startswith("#")
        )
        prose_stripped = code_only.replace("urllib.request", "").replace("blocking urllib", "")
        check(
            "dispatcher no longer imports or calls urllib",
            "import urllib" not in code_only and "urllib.request" not in code_only,
        )
        check("dispatcher still uses an async HTTP client", "httpx.AsyncClient" in code_only)
        check("dispatcher no longer reads a CWD-relative .env", "dotenv_values" not in code_only)
        check("dispatcher no longer falls back to SMS", "twilio_sms_fallback" not in prose_stripped)
        check(
            "dispatcher hardcodes no sandbox or test sender number",
            "+14155238886" not in source and "+15005550006" not in source,
        )
        dispatch_source = source.split("async def send_whatsapp_alert")[-1]
        check("dispatch path hardcodes no fake recipient", "+919876543210" not in dispatch_source)
    finally:
        (
            settings.TWILIO_ACCOUNT_SID,
            settings.TWILIO_AUTH_TOKEN,
            settings.TWILIO_WHATSAPP_NUMBER,
            settings.TWILIO_CONTENT_SID,
            settings.TWILIO_MESSAGING_SERVICE_SID,
        ) = original_config
        whatsapp._build_client = original_builder
        wa_logger.removeHandler(capture)

    if _failures:
        print(f"\n{len(_failures)} WhatsApp offline check(s) failed.")
        return 1
    print("\nAll WhatsApp offline checks passed; no Twilio request was made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

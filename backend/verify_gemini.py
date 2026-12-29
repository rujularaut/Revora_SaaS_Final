"""Offline verification for Gemini provider behavior and graceful fallbacks.

Run from backend/ with the project's virtual environment. This verifier installs a
fake SDK client and always clears the configured key before testing; it never makes
an HTTP request or requires a Gemini API key.
"""

import asyncio
from types import SimpleNamespace

from app.core import ai, gemini_client
from app.core.config import settings
from app.core.review_metrics import is_negative


_failures = []


def is_negative_review(sentiment, rating):
    return is_negative(SimpleNamespace(sentiment=sentiment, rating=rating, google_review_id=None))


def check(label, condition):
    print(f"[{'PASS' if condition else 'FAIL'}] {label}")
    if not condition:
        _failures.append(label)


class FakeTypes:
    class HttpOptions:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class GenerateContentConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs


class FakeModels:
    def __init__(self):
        self.started = []
        self.configs = []
        self.in_flight = 0
        self.max_in_flight = 0

    async def generate_content(self, *, model, contents, config):
        self.started.append((model, contents))
        self.configs.append(config.kwargs)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        await asyncio.sleep(0.2)
        if config.kwargs["response_schema"].__name__ == "_ReplyOutput":
            parsed = {"reply": "Thank you for sharing your feedback."}
        else:
            parsed = {"sentiment": "Negative", "score": 1.8, "confidence": -0.4}
        self.in_flight -= 1
        return SimpleNamespace(
            parsed=parsed,
            candidates=[SimpleNamespace(finish_reason="STOP")],
            usage_metadata=SimpleNamespace(
                prompt_token_count=12,
                candidates_token_count=8,
                total_token_count=20,
            ),
        )


class FakeAsyncClient:
    def __init__(self, models):
        self.models = models


class FakeGenAI:
    def __init__(self, models):
        self.models = models
        self.client_options = []

    def Client(self, **kwargs):
        self.client_options.append(kwargs)
        return SimpleNamespace(aio=FakeAsyncClient(self.models))


async def main():
    original_key = settings.GEMINI_API_KEY
    original_model = settings.GEMINI_MODEL
    original_timeout = settings.GEMINI_TIMEOUT_SECONDS
    original_temperature = settings.GEMINI_TEMPERATURE
    original_openai_key = settings.OPENAI_API_KEY
    original_loader = gemini_client._load_genai
    original_generate_reply = gemini_client.generate_reply
    original_analyze_sentiment = gemini_client.analyze_sentiment
    try:
        settings.GEMINI_API_KEY = None
        try:
            await gemini_client.generate_reply("review", 4)
            check("missing key raises a provider error", False)
        except gemini_client.GeminiNotConfiguredError:
            check("missing key raises a provider error", True)

        check("unknown tone normalizes to Warm", gemini_client.normalize_tone("unknown") == "Warm")
        check("empty tone normalizes to Warm", gemini_client.normalize_tone("") == "Warm")
        check("canonical tone list contains exactly the seven approved values", gemini_client.CANONICAL_TONES == (
            "Warm", "Casual", "Formal", "Professional", "Friendly", "Apologetic", "Premium"
        ))
        check("Empathetic is not a canonical tone", gemini_client.normalize_tone("Empathetic") == "Warm")

        fallback_matrix = [
            ai._get_fallback_reply("review", rating, "Pat", tone, "Example Shop")
            for rating in (5, 3, 1)
            for tone in gemini_client.CANONICAL_TONES
        ]
        check("all 21 tone/rating fallback combinations return a reply", (
            len(fallback_matrix) == 21 and all(isinstance(reply, str) and reply.strip() for reply in fallback_matrix)
        ))

        models = FakeModels()
        fake_genai = FakeGenAI(models)
        gemini_client._load_genai = lambda: (fake_genai, FakeTypes)
        settings.GEMINI_API_KEY = "offline-dummy-key"
        settings.GEMINI_MODEL = "offline-test-model"
        settings.GEMINI_TIMEOUT_SECONDS = 20
        settings.GEMINI_TEMPERATURE = 0.7
        reply, sentiment = await asyncio.gather(
            gemini_client.generate_reply(
                "Great staff", 4, "Pat", "Example Shop", "warm", "Keep it short", "English"
            ),
            gemini_client.analyze_sentiment("The staff were rude", 3),
        )
        check("reply and sentiment are separate structured SDK requests", len(models.started) == 2)
        check("both SDK operations overlap in flight", models.max_in_flight == 2)
        check("reply metadata includes engine/model/canonical tone", (
            reply.engine == "gemini" and reply.model == "offline-test-model" and reply.tone == "Warm"
        ))
        check("sentiment label stays in the existing vocabulary", sentiment.sentiment == "Negative")
        check("Gemini sentiment success records source as gemini", sentiment.source == "gemini")
        check("sentiment values clamp to 0..1", sentiment.score == 1.0 and sentiment.confidence == 0.0)
        check("token counts remain transient metadata", reply.usage["total_tokens"] == 20)
        check("configured model and structured JSON schema are sent", all(
            call[0] == "offline-test-model" for call in models.started
        ) and all(config["response_mime_type"] == "application/json" for config in models.configs))
        check("timeout and temperature settings are applied", (
            all(options["http_options"].kwargs["timeout"] == 20000 for options in fake_genai.client_options)
            and all(config["temperature"] == 0.7 for config in models.configs)
        ))

        async def fail_reply(**_kwargs):
            raise gemini_client.GeminiError("offline simulated failure")

        async def fail_sentiment(**_kwargs):
            raise gemini_client.GeminiError("offline simulated failure")

        gemini_client.generate_reply = fail_reply
        gemini_client.analyze_sentiment = fail_sentiment
        settings.OPENAI_API_KEY = None
        fallback_reply, fallback_sentiment = await asyncio.gather(
            ai.generate_ai_reply("Bad visit", 3, customer_name="Pat", tone="unknown"),
            ai.analyze_review_sentiment("Bad visit", 3),
        )
        check("reply failure returns a template fallback", fallback_reply["engine"] == "template_fallback")
        check("sentiment failure uses rating fallback", (
            fallback_sentiment.source == "rating" and fallback_sentiment.sentiment == "Neutral"
        ))
        check("rating fallback confidence is null", fallback_sentiment.confidence is None)
        check("Gemini-negative 3-star review is alertable", is_negative_review("Negative", 3))
        check("existing 1-2 star alert behavior remains", (
            is_negative_review("Neutral", 2) and is_negative_review("Positive", 1)
        ))
        check("non-negative 3-star review is not alertable", not is_negative_review("Neutral", 3))
    finally:
        settings.GEMINI_API_KEY = original_key
        settings.GEMINI_MODEL = original_model
        settings.GEMINI_TIMEOUT_SECONDS = original_timeout
        settings.GEMINI_TEMPERATURE = original_temperature
        settings.OPENAI_API_KEY = original_openai_key
        gemini_client._load_genai = original_loader
        gemini_client.generate_reply = original_generate_reply
        gemini_client.analyze_sentiment = original_analyze_sentiment

    if _failures:
        print(f"\n{len(_failures)} Gemini offline check(s) failed.")
        return 1
    print("\nAll Gemini offline checks passed; no network calls were made.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
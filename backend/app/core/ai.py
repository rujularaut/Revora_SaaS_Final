import asyncio
import logging
from typing import Optional, Dict, Any

import httpx

from app.core.ai_output import (
    BlockedOutput, MalformedOutput, TruncatedOutput, checked_reply, english_suits, with_retry,
)
from app.core.config import settings
from app.core import gemini_client

logger = logging.getLogger(__name__)

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
OPENAI_MODEL = "gpt-4o-mini"
#: For all attempts together.
OPENAI_TIMEOUT_SECONDS = 10
#: 60 words need several times more tokens in Hindi than in English.
OPENAI_MAX_TOKENS = 600


def _get_fallback_reply(
    review_text: str,
    rating: int,
    customer_name: str,
    tone: str = "Warm",
    business_name: str = "Our Business",
) -> str:
    """Intelligent dynamic template reply generator when OPENAI_API_KEY is not set."""
    name_str = customer_name.strip() if customer_name else "Valued Customer"
    tone = gemini_client.normalize_tone(tone)
    
    if rating >= 4:
        templates = {
            "Warm": f"Hi {name_str}, thank you so much for choosing {business_name}! We're delighted you enjoyed your experience and look forward to welcoming you back.",
            "Casual": f"Hey {name_str}! Thanks for the great review. We're glad you enjoyed {business_name} and hope to see you again soon!",
            "Formal": f"Dear {name_str}, thank you for your excellent review of {business_name}. We appreciate your patronage and look forward to serving you again.",
            "Professional": f"Dear {name_str}, thank you for choosing {business_name}! We are thrilled to hear you had a great 5-star experience with us. We appreciate your support and look forward to serving you again soon.",
            "Friendly": f"Hi {name_str}! Thanks so much for the lovely review. We're happy you enjoyed your visit to {business_name} and can't wait to see you again!",
            "Apologetic": f"Dear {name_str}, thank you for your kind review. We're grateful you chose {business_name} and are glad we could provide a positive experience.",
            "Premium": f"Dear {name_str}, thank you for choosing {business_name}. We are delighted your experience met our highest standards and look forward to welcoming you again.",
        }
    elif rating == 3:
        templates = {
            "Warm": f"Hi {name_str}, thank you for sharing your feedback about {business_name}. We appreciate your honest thoughts and will keep working to make your next visit even better.",
            "Casual": f"Hey {name_str}, thanks for the feedback about {business_name}. We appreciate it and will keep working to make your next visit better.",
            "Formal": f"Dear {name_str}, thank you for reviewing {business_name}. We value your considered feedback and will use it as we continue to improve our service.",
            "Professional": f"Dear {name_str}, thank you for taking the time to review {business_name}. We appreciate your honest feedback and are constantly working to improve our services.",
            "Friendly": f"Hi {name_str}, thanks for stopping by {business_name}! We appreciate your feedback and hope to make your next visit even better.",
            "Apologetic": f"Dear {name_str}, thank you for your honest feedback. We're sorry we did not make your experience at {business_name} better, and we'll work to improve.",
            "Premium": f"Dear {name_str}, thank you for sharing your perspective. We appreciate your feedback and will review how we can make your next visit to {business_name} exceptional.",
        }
    else:
        templates = {
            "Warm": f"Hi {name_str}, we're sorry your experience at {business_name} fell short. Thank you for letting us know. Please reach out to us directly so we can try to make things right.",
            "Casual": f"Hi {name_str}, we're really sorry things didn't go well at {business_name}. Please get in touch so we can understand what happened and make it right.",
            "Formal": f"Dear {name_str}, please accept our sincere apologies that your experience at {business_name} did not meet expectations. We invite you to contact us so we may address your concerns.",
            "Professional": f"Dear {name_str}, we sincerely apologize for falling short of your expectations at {business_name}. Please contact us directly so we can resolve this matter for you immediately.",
            "Friendly": f"Hi {name_str}, we are so sorry your experience wasn't up to par! Please reach out to our team so we can make things right.",
            "Apologetic": f"Dear {name_str}, we sincerely apologize for your disappointing experience at {business_name}. We take your concerns seriously and would appreciate the chance to make things right.",
            "Premium": f"Dear {name_str}, we regret that your experience did not reflect the level of service we strive to provide. Please contact us personally so we may address this with care.",
        }

    return templates.get(tone, templates["Professional"])


def longest_generation_seconds() -> int:
    """Both providers, each with its own time for all attempts."""
    return gemini_client.timeout_seconds() + OPENAI_TIMEOUT_SECONDS


def _build_client() -> httpx.AsyncClient:
    """Create the async HTTP client used for OpenAI calls (overridable in tests)."""
    return httpx.AsyncClient(timeout=OPENAI_TIMEOUT_SECONDS)


def _openai_text(data: Any) -> str:
    """The complete answer in a chat completion."""
    try:
        choice = data["choices"][0]
        reason, message = choice["finish_reason"], choice["message"]
        refused, text = message.get("refusal"), message.get("content")
    except (KeyError, IndexError, TypeError, AttributeError):
        raise MalformedOutput("OpenAI returned an unexpected response.") from None
    if refused or reason == "content_filter":
        raise BlockedOutput("OpenAI refused to answer.")
    if reason != "stop":
        raise TruncatedOutput("OpenAI did not finish its answer.")
    return text


async def _openai_reply(
    review_text: str, rating: int, customer_name: str, tone: str, business_name: str,
    custom_instructions: Optional[str], language_preference: Optional[str],
) -> str:
    payload = {
        "model": OPENAI_MODEL,
        "messages": [
            {
                "role": "system",
                "content": "Answer with the text of the reply only.\n"
                + gemini_client.reply_rules(tone, custom_instructions, language_preference),
            },
            {
                "role": "user",
                "content": gemini_client.review_data(
                    review_text, rating, business_name=business_name, customer_name=customer_name or "Valued Customer"),
            },
        ],
        "max_tokens": OPENAI_MAX_TOKENS,
        "temperature": 0.7,
    }

    async def attempt() -> str:
        # Loading the certificates takes long enough to hold up other requests.
        async with await asyncio.to_thread(_build_client) as client:
            response = await client.post(
                OPENAI_URL, json=payload, headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"})
        response.raise_for_status()
        try:
            data = response.json()
        except ValueError:
            raise MalformedOutput("OpenAI returned no JSON.") from None
        return checked_reply(
            _openai_text(data),
            review_text=review_text or "",
            customer_name=customer_name or "",
            business_name=business_name or "",
            custom_instructions=custom_instructions,
            language=language_preference,
        )

    return await with_retry(attempt, OPENAI_TIMEOUT_SECONDS)


async def generate_ai_reply(
    review_text: str,
    rating: int,
    customer_name: str = "",
    tone: str = "Warm",
    business_name: str = "TickReply",
    custom_instructions: Optional[str] = None,
    language_preference: Optional[str] = None,
    template_fallback: bool = True,
    allow_provider_fallback: bool = True,
) -> Dict[str, Any]:
    """
    Gemini-first reply generation, with OpenAI as the second choice if it is configured and allowed.

    `status` says what the text is: "generated" by an AI, or "fallback" for a fixed template. With
    `template_fallback=False`, as for reviews, there is no template: "failed" and an empty reply.
    The templates are in English. Where that is not the language asked for, there is none either:
    "unavailable" and an empty reply.
    Only complete and valid replies count as generated: see app/core/ai_output.py.
    """
    tone = gemini_client.normalize_tone(tone)
    try:
        result = await gemini_client.generate_reply(
            review_text=review_text,
            rating=rating,
            customer_name=customer_name,
            business_name=business_name,
            tone=tone,
            custom_instructions=custom_instructions,
            language_preference=language_preference,
        )
        return {
            "reply": result.reply,
            "engine": result.engine,
            "model": result.model,
            "tone": result.tone,
            "status": result.status,
            "usage": result.usage,
        }
    except Exception as err:
        logger.warning("Gemini reply generation failed (%s).", type(err).__name__)

    # 2. OpenAI API
    if allow_provider_fallback and settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.startswith("sk-"):
        try:
            reply = await _openai_reply(
                review_text, rating, customer_name, tone, business_name, custom_instructions, language_preference)
            return {
                "reply": reply,
                "engine": "live_openai",
                "model": OPENAI_MODEL,
                "tone": tone,
                "status": "generated",
                "usage": {},
            }
        except Exception as err:
            logger.warning("OpenAI request failed (%s).", type(err).__name__)
    
    if not template_fallback:
        return {"reply": "", "engine": None, "model": None, "tone": tone, "status": "failed", "usage": {}}
    if not english_suits(review_text, language_preference):
        return {"reply": "", "engine": None, "model": None, "tone": tone, "status": "unavailable", "usage": {}}
    # Fallback when key is missing or call fails
    fallback = _get_fallback_reply(
        review_text=review_text,
        rating=rating,
        customer_name=customer_name,
        tone=tone,
        business_name=business_name
    )
    return {
        "reply": fallback,
        "engine": "template_fallback",
        "model": None,
        "tone": tone,
        "status": "fallback",
        "usage": {},
    }


async def analyze_review_sentiment(review_text: str, rating: int):
    """Analyze sentiment independently; retain the rating fallback on any error."""
    try:
        return await gemini_client.analyze_sentiment(review_text=review_text, rating=rating)
    except Exception as err:
        logger.warning("Gemini sentiment analysis failed (%s); using rating fallback.", type(err).__name__)
        return gemini_client.sentiment_from_rating(rating)

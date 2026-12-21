import json
import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple, Type

from pydantic import BaseModel

from app.core.config import settings

logger = logging.getLogger(__name__)

CANONICAL_TONES: Tuple[str, ...] = (
    "Warm", "Casual", "Formal", "Professional", "Friendly", "Apologetic", "Premium"
)
DEFAULT_TONE = "Warm"
SENTIMENT_LABELS: Tuple[str, ...] = ("Positive", "Neutral", "Negative")
POSITIVE_CUTOFF = 0.6
NEGATIVE_CUTOFF = 0.4

TONE_DIRECTIVES = {
    "Warm": "Be warm, grateful, personal, and human.",
    "Casual": "Be relaxed and conversational; contractions are fine.",
    "Formal": "Be formal and businesslike; avoid slang and exclamation marks.",
    "Professional": "Be polished, courteous, neutral, and precise.",
    "Friendly": "Be approachable and upbeat without overdoing it.",
    "Apologetic": "Apologize sincerely, own shortcomings, and do not make excuses.",
    "Premium": "Use a refined, attentive, concierge-level voice.",
}


class GeminiError(Exception):
    """Base error for Gemini integration failures."""


class GeminiNotConfiguredError(GeminiError):
    """Raised when the server-side Gemini API key is missing."""


class GeminiSDKUnavailableError(GeminiError):
    """Raised when the official Google GenAI SDK is unavailable."""


class _ReplyOutput(BaseModel):
    reply: str


class _SentimentOutput(BaseModel):
    sentiment: str
    score: float
    confidence: float


@dataclass
class ReplyResult:
    reply: str
    engine: str = "gemini"
    model: Optional[str] = None
    tone: str = DEFAULT_TONE
    status: str = "generated"
    usage: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SentimentResult:
    sentiment: str
    score: float
    confidence: Optional[float]
    source: str = "gemini"
    model: Optional[str] = None
    status: str = "generated"
    usage: Dict[str, Any] = field(default_factory=dict)


def normalize_tone(tone: Optional[str]) -> str:
    if tone:
        cleaned = tone.strip().casefold()
        for canonical in CANONICAL_TONES:
            if canonical.casefold() == cleaned:
                return canonical
    return DEFAULT_TONE


def rating_sentiment(rating: int) -> Tuple[str, float]:
    try:
        value = max(1, min(5, int(rating)))
    except (TypeError, ValueError):
        value = 3
    if value >= 4:
        return "Positive", round(value / 5.0, 4)
    if value == 3:
        return "Neutral", round(value / 5.0, 4)
    return "Negative", round(value / 5.0, 4)


def sentiment_from_rating(rating: int) -> SentimentResult:
    sentiment, score = rating_sentiment(rating)
    return SentimentResult(
        sentiment=sentiment,
        score=score,
        confidence=None,
        source="rating",
        status="fallback",
    )


def label_from_score(score: float) -> str:
    if score >= POSITIVE_CUTOFF:
        return "Positive"
    if score < NEGATIVE_CUTOFF:
        return "Negative"
    return "Neutral"


def _load_genai():
    """The sole import boundary for the Google GenAI SDK."""
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise GeminiSDKUnavailableError(
            "Install the official google-genai package from backend/requirements.txt."
        ) from exc
    return genai, types


def gemini_api_key() -> str:
    return (settings.GEMINI_API_KEY or "").strip()


def is_gemini_configured() -> bool:
    return bool(gemini_api_key())


def get_gemini_model() -> str:
    return (settings.GEMINI_MODEL or "").strip() or "gemini-3.5-flash-lite"


def get_gemini_client():
    if not is_gemini_configured():
        raise GeminiNotConfiguredError("Gemini is not configured.")
    genai, types = _load_genai()
    timeout_ms = max(1, int(settings.GEMINI_TIMEOUT_SECONDS)) * 1000
    return genai.Client(
        api_key=gemini_api_key(),
        http_options=types.HttpOptions(timeout=timeout_ms),
    ).aio


def _usage_from(response: Any) -> Dict[str, Any]:
    metadata = getattr(response, "usage_metadata", None)
    if metadata is None:
        return {}
    return {
        "prompt_tokens": getattr(metadata, "prompt_token_count", None),
        "completion_tokens": getattr(metadata, "candidates_token_count", None),
        "total_tokens": getattr(metadata, "total_token_count", None),
    }


def _parsed_output(response: Any, output_type: Type[BaseModel]) -> BaseModel:
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, output_type):
        return parsed
    if isinstance(parsed, dict):
        return output_type.model_validate(parsed)
    text = getattr(response, "text", None)
    if not text:
        raise GeminiError("Gemini returned an empty structured response.")
    try:
        return output_type.model_validate(json.loads(text))
    except (ValueError, TypeError) as exc:
        raise GeminiError("Gemini returned invalid structured JSON.") from exc


async def _generate_structured(prompt: str, output_type: Type[BaseModel]):
    _genai, types = _load_genai()
    client = get_gemini_client()
    response = await client.models.generate_content(
        model=get_gemini_model(),
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=float(settings.GEMINI_TEMPERATURE),
            response_mime_type="application/json",
            response_schema=output_type,
        ),
    )
    return _parsed_output(response, output_type), _usage_from(response)


def _log_usage(operation: str, usage: Dict[str, Any]) -> None:
    if usage:
        logger.info("Gemini %s token usage (log only): %s", operation, usage)


async def generate_reply(
    review_text: str,
    rating: int,
    customer_name: str = "",
    business_name: str = "Our Business",
    tone: Optional[str] = None,
    custom_instructions: Optional[str] = None,
    language_preference: Optional[str] = None,
) -> ReplyResult:
    canonical_tone = normalize_tone(tone)
    language = (language_preference or "Auto-detect").strip()
    language_rule = (
        f"Write the reply in {language}."
        if language and language.casefold() != "auto-detect"
        else "Match the language used in the review."
    )
    instructions = (custom_instructions or "").strip()
    prompt = (
        "Return JSON with a single string field named reply. Draft a concise, genuine "
        "business-owner response to this review. Do not invent facts, promise "
        "compensation, or mention AI. Keep it under 60 words.\n"
        f"Business: {business_name}\nCustomer: {customer_name or 'Valued Customer'}\n"
        f"Rating: {rating}/5\nReview: {review_text or '[No written review]'}\n"
        f"Tone: {TONE_DIRECTIVES[canonical_tone]}\n{language_rule}\n"
        f"Additional business instructions: {instructions or 'None'}"
    )
    output, usage = await _generate_structured(prompt, _ReplyOutput)
    _log_usage("reply", usage)
    # PostgreSQL cannot store NUL characters.
    reply = output.reply.replace("\x00", "").strip()
    if not reply:
        raise GeminiError("Gemini returned an empty reply.")
    return ReplyResult(
        reply=reply,
        model=get_gemini_model(),
        tone=canonical_tone,
        usage=usage,
    )


def _clamp_unit(value: Any, field_name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise GeminiError(f"Gemini returned an invalid {field_name}.") from exc
    if not math.isfinite(number):
        raise GeminiError(f"Gemini returned an invalid {field_name}.")
    return max(0.0, min(1.0, number))


async def analyze_sentiment(review_text: str, rating: int) -> SentimentResult:
    prompt = (
        "Analyze the customer's sentiment, not the star rating alone. Return JSON "
        "with sentiment (exactly Positive, Neutral, or Negative), score (0 to 1, "
        "where 0 is very negative and 1 is very positive), and confidence (0 to 1). "
        "Use rating as context, but prioritize text that clearly expresses dissatisfaction.\n"
        f"Rating: {rating}/5\nReview: {review_text or '[No written review]'}"
    )
    output, usage = await _generate_structured(prompt, _SentimentOutput)
    score = _clamp_unit(output.score, "sentiment score")
    confidence = _clamp_unit(output.confidence, "sentiment confidence")
    label = str(output.sentiment).strip().casefold()
    sentiment = next(
        (canonical for canonical in SENTIMENT_LABELS if canonical.casefold() == label),
        label_from_score(score),
    )
    _log_usage("sentiment", usage)
    return SentimentResult(
        sentiment=sentiment,
        score=score,
        confidence=confidence,
        model=get_gemini_model(),
        usage=usage,
    )
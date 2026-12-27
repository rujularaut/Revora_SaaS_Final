import logging
from typing import Optional, Dict, Any
import urllib.request
import json
from app.core.config import settings
from app.core import gemini_client

logger = logging.getLogger(__name__)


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
            logger.info("OPENAI_API_KEY detected. Executing live OpenAI completion request.")
            language = (language_preference or "Auto-detect").strip()
            language_rule = (
                f" Write in {language}."
                if language and language.casefold() != "auto-detect"
                else " Match the review's language."
            )
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "system",
                        "content": f"You are a customer relationship manager for {business_name}. Draft a short, concise, and helpful reply to the review below in a {tone} tone. Max 60 words.{language_rule} Additional instructions: {custom_instructions or 'None'}"
                    },
                    {
                        "role": "user",
                        "content": f"Customer Name: {customer_name}\nRating: {rating}/5 stars\nReview Text: {review_text}"
                    }
                ],
                "max_tokens": 100,
                "temperature": 0.7
            }
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {settings.OPENAI_API_KEY}"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                generated_text = res_data["choices"][0]["message"]["content"].strip()
                if not generated_text:
                    raise ValueError("empty reply")
                return {
                    "reply": generated_text,
                    "engine": "live_openai",
                    "model": "gpt-4o-mini",
                    "tone": tone,
                    "status": "generated",
                    "usage": {},
                }
        except Exception as err:
            logger.warning("OpenAI request failed (%s).", type(err).__name__)
    
    if not template_fallback:
        return {"reply": "", "engine": None, "model": None, "tone": tone, "status": "failed", "usage": {}}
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

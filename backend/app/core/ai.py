import logging
import random
from typing import Optional, Dict, Any
import urllib.request
import json
from app.core.config import settings

logger = logging.getLogger(__name__)


def _get_fallback_reply(
    review_text: str,
    rating: int,
    customer_name: str,
    tone: str = "Professional",
    business_name: str = "Our Business",
) -> str:
    """Intelligent dynamic template reply generator when OPENAI_API_KEY is not set."""
    name_str = customer_name.strip() if customer_name else "Valued Customer"
    
    if rating >= 4:
        templates = {
            "Professional": f"Dear {name_str}, thank you for choosing {business_name}! We are thrilled to hear you had a great 5-star experience with us. We appreciate your support and look forward to serving you again soon.",
            "Friendly": f"Hi {name_str}! Thanks a million for the awesome review! 😊 We're super happy you enjoyed your visit to {business_name}. See you next time!",
            "Empathetic": f"Dear {name_str}, your wonderful words mean the world to our team at {business_name}. Thank you so much for taking the time to share your feedback!",
            "Casual": f"Hey {name_str}! Thanks for the love! Glad you had a great time at {business_name}. Catch you soon! 🚀"
        }
    elif rating == 3:
        templates = {
            "Professional": f"Dear {name_str}, thank you for taking the time to review {business_name}. We appreciate your honest feedback and are constantly working to improve our services.",
            "Friendly": f"Hi {name_str}, thanks for stopping by {business_name}! We appreciate your feedback and hope to make your next visit even better.",
            "Empathetic": f"Dear {name_str}, thank you for sharing your experience. We hear you loud and clear and will address your feedback directly with our team.",
            "Casual": f"Hey {name_str}, thanks for the input! We're always trying to level up at {business_name}, so thanks for letting us know."
        }
    else:
        templates = {
            "Professional": f"Dear {name_str}, we sincerely apologize for falling short of your expectations at {business_name}. Please contact us directly so we can resolve this matter for you immediately.",
            "Friendly": f"Hi {name_str}, we are so sorry your experience wasn't up to par! Please reach out to our team so we can make things right.",
            "Empathetic": f"Dear {name_str}, we are deeply sorry for your experience. Your satisfaction is our top priority, and we would appreciate the opportunity to discuss this further with you.",
            "Casual": f"Hey {name_str}, really sorry to hear that things didn't go smoothly. Please drop us a line so we can fix this for you!"
        }

    return templates.get(tone, templates["Professional"])


async def generate_ai_reply(
    review_text: str,
    rating: int,
    customer_name: str = "",
    tone: str = "Professional",
    business_name: str = "Revora SaaS",
) -> Dict[str, Any]:
    """
    Plug-and-play AI reply generator.
    - Uses OpenAI API if OPENAI_API_KEY is configured in settings/env.
    - Automatically falls back to intelligent template engine if key is absent.
    """
    # 1. Google Gemini API (100% Free)
    if settings.GEMINI_API_KEY and len(settings.GEMINI_API_KEY.strip()) > 10:
        try:
            logger.info("GEMINI_API_KEY detected. Executing live Google Gemini 1.5 Flash request.")
            prompt = (
                f"You are a customer relationship manager for {business_name}. "
                f"Draft a short, concise, and helpful reply to the review below in a {tone} tone. Max 60 words.\n\n"
                f"Customer Name: {customer_name}\n"
                f"Rating: {rating}/5 stars\n"
                f"Review Text: {review_text}"
            )
            payload = {
                "contents": [{
                    "parts": [{"text": prompt}]
                }]
            }
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={settings.GEMINI_API_KEY.strip()}"
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as response:
                res_data = json.loads(response.read().decode("utf-8"))
                generated_text = res_data["candidates"][0]["content"]["parts"][0]["text"].strip()
                return {
                    "reply": generated_text,
                    "engine": "live_gemini",
                    "tone": tone
                }
        except Exception as err:
            logger.warning(f"Google Gemini API call failed: {err}. Falling back to standard template engine.")

    # 2. OpenAI API
    if settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.startswith("sk-"):
        try:
            logger.info("OPENAI_API_KEY detected. Executing live OpenAI completion request.")
            payload = {
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "system",
                        "content": f"You are a customer relationship manager for {business_name}. Draft a short, concise, and helpful reply to the review below in a {tone} tone. Max 60 words."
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
                return {
                    "reply": generated_text,
                    "engine": "live_openai",
                    "tone": tone
                }
        except Exception as err:
            logger.warning(f"OpenAI API call failed or timed out: {err}. Falling back to standard template engine.")
    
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
        "tone": tone
    }

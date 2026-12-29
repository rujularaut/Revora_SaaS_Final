"""What an AI provider may take, and which of its answers may become a draft. The same for every provider.

An answer is a draft only if it is complete, storable, short enough for Google, written in the
configured language and free of contact details that the business did not give. Everything else is
an AIOutputError: it is asked for once more, and after that there is no draft.
"""
import asyncio
import logging
import re
import unicodedata
from typing import Awaitable, Callable, Dict, Optional, TypeVar

import httpx

from app.core.review_decisions import MAX_REPLY_BYTES

logger = logging.getLogger(__name__)
T = TypeVar("T")

#: Including the first one.
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.5
RETRY_STATUS_CODES = (408, 429, 500, 502, 503, 504)


class AIOutputError(Exception):
    """The provider answered, but the answer cannot be used. Never contains the answer itself."""
    retry = True


class TruncatedOutput(AIOutputError):
    """The provider stopped before the answer was complete."""


class BlockedOutput(AIOutputError):
    """The provider refused to answer. Asking the same again does not help."""
    retry = False


class MalformedOutput(AIOutputError):
    """The answer does not have the agreed form, or has no text."""


class OversizedOutput(AIOutputError):
    """The reply is longer than Google allows."""


class WrongLanguage(AIOutputError):
    """The reply is not in the configured language."""


class UnexpectedContact(AIOutputError):
    """The reply has a link, an email address or a phone number that the business did not give."""


def _is_temporary(err: Exception) -> bool:
    if isinstance(err, AIOutputError):
        return err.retry
    if isinstance(err, (httpx.TransportError, TimeoutError)):
        return True
    code = err.response.status_code if isinstance(err, httpx.HTTPStatusError) else getattr(err, "code", None)
    return code in RETRY_STATUS_CODES


async def with_retry(call: Callable[[], Awaitable[T]], seconds: float) -> T:
    """At most MAX_ATTEMPTS calls, and `seconds` for all of them together."""
    async with asyncio.timeout(seconds):
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return await call()
            except Exception as err:
                if attempt == MAX_ATTEMPTS or not _is_temporary(err):
                    raise
                logger.warning("AI attempt %d failed (%s); trying again.", attempt, type(err).__name__)
                pause = 0 if isinstance(err, AIOutputError) else RETRY_DELAY_SECONDS
            await asyncio.sleep(pause)
    raise AssertionError("unreachable")


# --- Language --------------------------------------------------------------------------------------
# Without a language library this can tell scripts apart, and English from Hindi in Latin letters.
# It cannot tell, for example, Hindi from Marathi or Spanish from French, and does not claim to.

#: Words that nearly every English reply has some of.
_ENGLISH = frozenset(
    "the and for of to with you your we our us thank thanks is are were have has this that it will "
    "hope see glad sorry please very from at".split())
#: Hindi words as they are written in Latin letters.
_HINDI = frozenset(
    "hai hain aap aapka aapke aapki aapko aapse hum hume humein humen hamara hamare hamari humara humare "
    "humari bahut bohot bahot dhanyavaad dhanyavad dhanyawad dhanyawaad shukriya ka ke ki ko mein nahi nahin "
    "kiya karne karte karenge kar liye accha acha achha acchi achi achhi tha thi aur yeh khushi laga lagi raha "
    "rahe rahi phir dobara swagat apna apne apni hua hui gaya gayi kuch kya kyun bhi jaldi zaroor zarur jarur "
    "maaf maafi khana seva".split())


def _scripts(text: str) -> Dict[str, float]:
    """The share of each script in the letters of the text."""
    counts: Dict[str, int] = {}
    for char in unicodedata.normalize("NFKC", text):
        if unicodedata.category(char)[0] in "LM":
            script = unicodedata.name(char, "").split(" ")[0]
            if script in ("HIRAGANA", "KATAKANA", "KATAKANA-HIRAGANA"):
                script = "CJK"
            if script not in ("", "COMBINING", "VARIATION", "MODIFIER"):
                counts[script] = counts.get(script, 0) + 1
    total = sum(counts.values())
    return {script: count / total for script, count in counts.items()}


def _words(text: str) -> list:
    return re.findall(r"[a-z]+", text.casefold())


def _is_english(text: str) -> bool:
    words = _words(text)
    english, hindi = [w for w in words if w in _ENGLISH], [w for w in words if w in _HINDI]
    if _scripts(text).get("LATIN", 0) < 0.7 or (len(set(hindi)) >= 3 and len(hindi) > len(english)):
        return False
    return len(words) < 8 or len(english) >= 2


def _is_hindi(text: str) -> bool:
    return _scripts(text).get("DEVANAGARI", 0) >= 0.5


def _is_hinglish(text: str) -> bool:
    """Hindi and English together, in Latin letters or in both scripts."""
    scripts, words = _scripts(text), _words(text)
    latin, devanagari = scripts.get("LATIN", 0), scripts.get("DEVANAGARI", 0)
    if latin < 0.1 or latin + devanagari < 0.9:
        return False
    return devanagari >= 0.1 or len(set(words) & _HINDI) >= (2 if len(words) >= 8 else 1)


def _is_like(review: str, reply: str) -> bool:
    """Whether the reply is in the language of the review, as far as that can be told."""
    accepted = {script for script, share in _scripts(review).items() if share >= 0.2}
    if not accepted:
        return True  # Only stars or emoji
    scripts = _scripts(reply)
    if max(scripts, key=scripts.get) not in accepted:
        return False
    # Google puts its translation and the original into one text. Either may be answered.
    if accepted != {"LATIN"} or "(original)" in review.casefold():
        return True
    words = _words(review)
    english, hindi = [w for w in words if w in _ENGLISH], [w for w in words if w in _HINDI]
    if len(set(hindi)) >= 3 and len(hindi) > len(english):
        return _is_hinglish(reply)
    if len(english) >= 2 and not hindi:
        return _is_english(reply)
    return True


def _has_language(reply: str, language: Optional[str], review: str) -> bool:
    name = (language or "").strip().casefold() or "auto-detect"
    if name == "auto-detect":
        return _is_like(review, reply)
    known = {"english": _is_english, "hindi": _is_hindi, "hinglish": _is_hinglish}
    return known[name](reply) if name in known else True


def english_suits(review: str, language: Optional[str]) -> bool:
    """Whether a fixed English text may stand in for a reply. Unlike a reply of the AI, it is certainly
    not in a language that we do not know."""
    name = (language or "").strip().casefold() or "auto-detect"
    if name == "auto-detect":
        return _is_like(review or "", "Thank you for your visit, we hope to see you again.")
    return name == "english"


# --- Contact details -------------------------------------------------------------------------------

_LINK = re.compile(r"(?:https?://|www\.)\S+|[\w.+-]+@[\w-]+\.\w[\w.-]*", re.IGNORECASE)
_DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b(?:/\S*)?", re.IGNORECASE)
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def _bare(link: str) -> str:
    return re.sub(r"^(?:https?://)?(?:www\.)?", "", link.casefold()).strip("/.,;:!?)]}>\"'")


def _has_unexpected_contact(reply: str, review: str, given: str) -> bool:
    """`given` is what the business itself wrote. A review can only suggest contact details."""
    links = [_bare(link) for link in _LINK.findall(reply)]
    # A name such as "shop.example" is only suspicious if it comes from the review.
    links += [_bare(name) for name in _DOMAIN.findall(reply) if _bare(name) in review.casefold()]
    if any(link not in given.casefold() for link in links):
        return True
    numbers = [re.sub(r"\D", "", number) for number in _PHONE.findall(reply)]
    given_digits = re.sub(r"\D", "", given)
    return any(len(number) >= 10 and number not in given_digits for number in numbers)


# --- The reply -------------------------------------------------------------------------------------


def checked_reply(
    reply: object,
    *,
    review_text: str = "",
    customer_name: str = "",
    business_name: str = "",
    custom_instructions: Optional[str] = None,
    language: Optional[str] = None,
) -> str:
    """The reply as it may be saved, or an AIOutputError."""
    if not isinstance(reply, str):
        raise MalformedOutput("The reply is not text.")
    # PostgreSQL cannot store NUL characters, nor half of a surrogate pair.
    reply = reply.replace("\x00", "").strip()
    try:
        size = len(reply.encode("utf-8"))
    except UnicodeEncodeError:
        raise MalformedOutput("The reply is not valid Unicode.") from None
    if size > MAX_REPLY_BYTES:
        raise OversizedOutput("The reply is too long.")
    # Names may be in another script than the reply around them.
    text = reply
    for name in filter(None, (business_name.strip(), customer_name.strip())):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", " ", text, flags=re.IGNORECASE)
    if not _scripts(reply):
        raise MalformedOutput("The reply has no words.")
    if _scripts(text) and not _has_language(text, language, review_text):
        raise WrongLanguage("The reply is not in the configured language.")
    if _has_unexpected_contact(reply, review_text, f"{custom_instructions or ''}\n{business_name}"):
        raise UnexpectedContact("The reply has contact details that the business did not give.")
    return reply

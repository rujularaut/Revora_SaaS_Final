"""Google Business Profile reviews: reading them and replying to them (API v4.9).

google_review_sync.py uses the reading part. NOTHING USES THE REPLYING PART YET: replies are
public as soon as Google accepts them.

The first part only talks HTTP. `review_pages` and `publish_reply` at the end add the
business's stored connection, which refreshes tokens. Failures are GoogleErrors with
distinct codes. Tokens, review texts and response bodies are never logged.
"""
import asyncio
import logging
import random
from dataclasses import dataclass
from datetime import datetime
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional, TypeVar
from urllib.parse import quote

import httpx

from app.core import google_client, google_connection
from app.core.database import AsyncSessionLocal
from app.core.google_client import ACCOUNT_NAME, LOCATION_NAME, GoogleError, Unauthorized
from app.core.review_decisions import MAX_REPLY_BYTES
from app.models.google import GoogleLocationLink
from app.models.review import Review

logger = logging.getLogger(__name__)

REVIEWS_URL = "https://mybusiness.googleapis.com/v4/{account}/{location}/reviews"
PAGE_SIZE = 50  # Google's maximum
#: 50,000 reviews of one location. Reaching it is an error, never a shortened list.
MAX_PAGES = 1000
MAX_PAGE_TOKEN_LENGTH = 4096

MAX_ATTEMPTS = 4
BASE_DELAY, MAX_DELAY = 1.0, 20.0  # seconds
#: Failures before the request was sent, so repeating it can never reply twice.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)

STAR_RATINGS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}
REPLY_STATES = ("PENDING", "APPROVED", "REJECTED")

_sleep = asyncio.sleep  # replaced in tests

T = TypeVar("T")


@dataclass(frozen=True)
class GoogleReply:
    comment: str
    updated_at: Optional[datetime]
    state: Optional[str]  # One of REPLY_STATES; None if Google does not say
    violation: Optional[str]  # Why a REJECTED reply was refused


@dataclass(frozen=True)
class GoogleReview:
    review_id: str
    reviewer_name: Optional[str]  # None if anonymous
    rating: int
    comment: str
    created_at: datetime
    updated_at: datetime
    reply: Optional[GoogleReply]


@dataclass(frozen=True)
class ReviewPage:
    reviews: List[GoogleReview]
    #: Entries that could not be understood. If not 0, the listing is not complete.
    skipped: int
    next_page_token: str  # "" on the last page
    total_count: Optional[int]
    average_rating: Optional[float]


# --- Requests -----------------------------------------------------------------


def _body(response: httpx.Response) -> Optional[Dict[str, Any]]:
    """The JSON object in the response, or None if there is none."""
    try:
        body = response.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def _error(response: httpx.Response) -> Exception:
    """Translate a failed response. Also the only place that logs one."""
    error = (_body(response) or {}).get("error")
    details = error.get("details") if isinstance(error, dict) else None
    details = [d for d in details if isinstance(d, dict)] if isinstance(details, list) else []
    reasons = {str(d["reason"]) for d in details if d.get("reason")}
    limits = [d["metadata"].get("quota_limit_value") for d in details if isinstance(d.get("metadata"), dict)]
    status = response.status_code
    logger.warning("Google reviews API failed (HTTP %s, %s)", status, ",".join(sorted(reasons))[:100] or "no reason")

    if status == 401 or "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in reasons:
        return Unauthorized()
    if "SERVICE_DISABLED" in reasons or "0" in map(str, limits):
        return GoogleError(
            "GOOGLE_API_NOT_APPROVED", "TickReply does not have access to Google reviews yet.", 503
        )
    if status == 429:
        return GoogleError("GOOGLE_RATE_LIMITED", "Google is limiting requests. Please try again shortly.", 503)
    if status == 403:
        return GoogleError(
            "GOOGLE_PERMISSION_DENIED", "This Google account cannot manage reviews of that location.", 403
        )
    if status == 404:
        return GoogleError("GOOGLE_NOT_FOUND", "Google no longer has that location or review.", 404)
    if status >= 500:
        return GoogleError("GOOGLE_UNAVAILABLE", "Google had a problem. Please try again.")
    return GoogleError(
        "GOOGLE_REQUEST_REJECTED",
        "Google refused the request. Please check that the location is verified on Google.",
        422,
    )


def _unexpected_response(what: str) -> GoogleError:
    logger.error("Unexpected answer from the Google reviews API: %s", what)
    return GoogleError("GOOGLE_UNAVAILABLE", "Google returned an unexpected response. Please try again.")


def _retry_delay(attempt: int, response: Optional[httpx.Response] = None) -> Optional[float]:
    """Seconds to wait before the next attempt; None to give up."""
    if attempt + 1 >= MAX_ATTEMPTS:
        return None
    retry_after = response.headers.get("Retry-After", "") if response is not None else ""
    if retry_after.isascii() and retry_after.isdigit():
        return float(retry_after) if int(retry_after) <= MAX_DELAY else None
    return random.uniform(0, min(MAX_DELAY, BASE_DELAY * 2 ** attempt))


async def _request(method: str, url: str, access_token: str, **kwargs: Any) -> Dict[str, Any]:
    """Send with bounded retries; return the body of a 200 response.

    Reads are repeated after any temporary failure. A write is only repeated if Google
    certainly did not process it. Otherwise it may have been published, and a blind
    repeat could overwrite a newer reply, so that is reported as unconfirmed instead.
    """
    is_read = method == "GET"
    unconfirmed = GoogleError(
        "GOOGLE_REPLY_UNCONFIRMED",
        "Google did not confirm the reply. It may have been published; check before trying again.",
    )
    attempt = 0
    while True:
        response = None
        try:
            async with google_client.build_client() as client:
                response = await client.request(
                    method, url, headers={"Authorization": f"Bearer {access_token}"}, **kwargs
                )
        except httpx.HTTPError as err:
            logger.warning("Google reviews request failed: %s", type(err).__name__)
            if not is_read and not isinstance(err, NOT_SENT):
                raise unconfirmed from None
            retry = True
            if isinstance(err, httpx.TimeoutException):
                failure = GoogleError("GOOGLE_TIMEOUT", "Google took too long to answer. Please try again.", 504)
            else:
                failure = GoogleError("GOOGLE_UNAVAILABLE", "Google could not be reached. Please try again.")
        else:
            body = _body(response)
            # "{}" is how Google says "no reviews". Anything unreadable must not look like it.
            if response.status_code == 200 and (body is not None or not is_read):
                return body or {}
            if response.status_code == 200:
                failure = _unexpected_response("no JSON object")
            else:
                failure = _error(response)
            if response.status_code >= 500 and not is_read:
                raise unconfirmed
            retry = getattr(failure, "code", "") in ("GOOGLE_RATE_LIMITED", "GOOGLE_UNAVAILABLE")

        delay = _retry_delay(attempt, response) if retry else None
        if delay is None:
            raise failure from None
        await _sleep(delay)
        attempt += 1


# --- Reading ------------------------------------------------------------------


def _timestamp(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value))
    if parsed.tzinfo is None:
        raise ValueError("timestamp without time zone")
    return parsed


def _is_review_id(value: Any) -> bool:
    # Opaque, but it becomes one URL path segment.
    return (
        isinstance(value, str)
        and 0 < len(value) <= 255
        and value.isprintable()
        and not set(value) & set("/ ")
        and value not in (".", "..")
    )


def _parse_reply(raw: Any) -> Optional[GoogleReply]:
    if not isinstance(raw, dict) or not raw.get("comment"):
        return None
    try:
        updated_at = _timestamp(raw.get("updateTime"))
    except ValueError:
        updated_at = None
    state = raw.get("reviewReplyState")
    state = state if state in REPLY_STATES else None
    violation = raw.get("policyViolation") if state == "REJECTED" else None
    return GoogleReply(
        comment=str(raw["comment"]),
        updated_at=updated_at,
        state=state,
        violation=str(violation)[:100] if violation else None,
    )


def _parse_review(raw: Any) -> GoogleReview:
    """Raises ValueError or KeyError if the review cannot be represented."""
    if not isinstance(raw, dict) or not _is_review_id(raw.get("reviewId")):
        raise ValueError("no usable review id")
    reviewer = raw.get("reviewer")
    reviewer = reviewer if isinstance(reviewer, dict) else {}
    name = "" if reviewer.get("isAnonymous") else str(reviewer.get("displayName") or "").strip()
    return GoogleReview(
        review_id=raw["reviewId"],
        reviewer_name=name[:255] or None,
        rating=STAR_RATINGS[str(raw.get("starRating"))],
        comment=str(raw.get("comment") or ""),
        created_at=_timestamp(raw.get("createTime")),
        updated_at=_timestamp(raw.get("updateTime")),
        reply=_parse_reply(raw.get("reviewReply")),
    )


def _reviews_url(account: str, location: str) -> str:
    if not ACCOUNT_NAME.fullmatch(account) or not LOCATION_NAME.fullmatch(location):
        raise ValueError("invalid account or location name")
    return REVIEWS_URL.format(account=account, location=location)


async def list_reviews(access_token: str, account: str, location: str, page_token: str = "") -> ReviewPage:
    """One page, most recently changed first."""
    params = {"pageSize": str(PAGE_SIZE), "orderBy": "updateTime desc"}
    if page_token:
        params["pageToken"] = page_token
    body = await _request("GET", _reviews_url(account, location), access_token, params=params)

    next_page_token = body.get("nextPageToken") or ""
    if not isinstance(next_page_token, str) or len(next_page_token) > MAX_PAGE_TOKEN_LENGTH:
        # Neither "last page" nor something to send back: the listing cannot go on.
        raise _unexpected_response("malformed page token")
    raw_reviews = body.get("reviews") or []
    raw_reviews = raw_reviews if isinstance(raw_reviews, list) else [raw_reviews]
    reviews = []
    for raw in raw_reviews:
        try:
            reviews.append(_parse_review(raw))
        except (ValueError, KeyError) as err:
            logger.warning("Skipped a Google review that could not be read: %s", type(err).__name__)
    total, average = body.get("totalReviewCount"), body.get("averageRating")
    return ReviewPage(
        reviews=reviews,
        skipped=len(raw_reviews) - len(reviews),
        next_page_token=next_page_token,
        total_count=total if isinstance(total, int) else None,
        average_rating=float(average) if isinstance(average, (int, float)) else None,
    )


# --- Replying -----------------------------------------------------------------


def validate_reply(comment: str) -> str:
    """Return the text to send, or raise a GoogleError the user can act on."""
    text = comment.strip()
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:  # Half of a surrogate pair, e.g. a cut emoji
        size = 0
    if not size or "\x00" in text:
        raise GoogleError("GOOGLE_REPLY_INVALID", "Please write a reply first.", 422)
    if size > MAX_REPLY_BYTES:
        raise GoogleError(
            "GOOGLE_REPLY_TOO_LONG",
            f"This reply is too long for Google ({size} of {MAX_REPLY_BYTES} bytes). Emoji and "
            "non-English letters count as several bytes.",
            422,
        )
    return text


async def update_reply(
    access_token: str, account: str, location: str, review_id: str, comment: str
) -> GoogleReply:
    """Create or replace the PUBLIC reply. Success means accepted: moderation follows."""
    text = validate_reply(comment)
    if not _is_review_id(review_id):
        raise ValueError("invalid review id")
    url = f"{_reviews_url(account, location)}/{quote(review_id, safe='')}/reply"
    body = await _request("PUT", url, access_token, json={"comment": text})
    return _parse_reply(body) or GoogleReply(comment=text, updated_at=None, state=None, violation=None)


# --- With the stored connection -----------------------------------------------


async def _call(business_id: int, operation: Callable[[str], Awaitable[T]]) -> T:
    """Use the stored connection in a session of its own: refreshing a token commits, which
    must not commit the caller's unfinished work, and a fresh session sees the new token."""
    async with AsyncSessionLocal() as db:
        return await google_connection.call(db, business_id, operation)


async def review_pages(link: GoogleLocationLink) -> AsyncIterator[ReviewPage]:
    """Every page of the linked location's reviews.

    Finishing without an exception means that Google's last page was reached. The token
    is checked for every page, so a long listing survives its expiry. It always ends: no
    page token is used twice, and there are at most MAX_PAGES pages.
    """
    business_id, account, location = link.business_id, link.google_account_name, link.google_location_name
    page_token, seen = "", set()
    for _ in range(MAX_PAGES):
        page = await _call(business_id, lambda token: list_reviews(token, account, location, page_token))
        yield page
        if not page.next_page_token:
            return
        if page.next_page_token in seen:
            raise _unexpected_response("repeated page token")
        seen.add(page.next_page_token)
        page_token = page.next_page_token
    raise _unexpected_response("too many pages")


async def publish_reply(link: GoogleLocationLink, review: Review, comment: str) -> GoogleReply:
    """Reply PUBLICLY to a review of the linked location. The caller records the result."""
    if (
        not review.google_review_id
        or review.business_id != link.business_id
        or review.location_id != link.location_id
        # The location may have been linked to another Google profile since.
        or review.google_location_name != link.google_location_name
    ):
        raise GoogleError("GOOGLE_REVIEW_NOT_LINKED", "This review does not belong to a linked Google location.", 409)
    account, location, review_id = link.google_account_name, link.google_location_name, review.google_review_id
    text = validate_reply(comment)
    return await _call(link.business_id, lambda token: update_reply(token, account, location, review_id, text))

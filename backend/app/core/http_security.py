"""Security headers on every response, and refusal of changes requested by other websites.

These headers protect the API. The website is served by its own host, which must send its
own: `npm run build` writes them to dist/_headers.
"""
import json
from typing import Dict
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

HEADERS = {
    # The API returns data, not pages: nothing in a response may load, run or be framed.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(), payment=(), usb=()",
    "Cross-Origin-Resource-Policy": "same-site",
    # Answers contain personal data and must not stay in a browser's or proxy's cache.
    "Cache-Control": "no-store",
}
HSTS = "max-age=31536000"


def security_headers(scheme: str) -> Dict[str, str]:
    # Behind a proxy the scheme comes from X-Forwarded-Proto, which uvicorn only reads from
    # trusted proxies (--forwarded-allow-ips).
    if scheme == "https" and not settings.is_local:
        return {**HEADERS, "Strict-Transport-Security": HSTS}
    return HEADERS


def is_allowed_origin(origin: str) -> bool:
    if origin in settings.allowed_origins:
        return True
    # Any port of this computer during development, like the CORS rule in app/main.py.
    try:
        url = urlsplit(origin)
        return settings.is_local and url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1")
    except ValueError:
        return False


class HttpSecurityMiddleware:
    def __init__(self, app: ASGIApp, docs_prefixes: tuple = ()):
        self.app = app
        self.docs_prefixes = docs_prefixes  # Swagger loads its own scripts; development only.

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in security_headers(scope.get("scheme", "http")).items():
                    if name == "Content-Security-Policy" and self.docs_prefixes and scope["path"].startswith(self.docs_prefixes):
                        continue
                    headers.setdefault(name, value)
            await send(message)

        # Browsers state the origin of every such request and scripts cannot forge it. This also
        # covers logging in, where no session exists yet. Servers such as Twilio send none.
        origin = Headers(scope=scope).get("origin")
        if scope["method"] not in SAFE_METHODS and origin is not None and not is_allowed_origin(origin):
            body = json.dumps({
                "detail": "This request came from another website.", "code": "ORIGIN_NOT_ALLOWED", "fields": None,
            }).encode()
            await send_with_headers({
                "type": "http.response.start",
                "status": 403,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return

        await self.app(scope, receive, send_with_headers)

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.background import BackgroundTask
from sqlalchemy.exc import SQLAlchemyError
from app.core import google_review_sync, whatsapp_outbox
from app.core.config import settings
from app.core.database import AsyncSessionLocal, require_current_schema
import app.models  # Ensures all model tables are registered
from app.routers import (
    health,
    auth,
    locations,
    settings as settings_router,
    reviews,
    analytics,
    admin,
    plans,
    billing,
    support,
    offers,
    webhooks,
    google,
)
from app.core.bootstrap import ensure_development_admin
from app.core.google_client import GoogleError
from app.core.http_security import HttpSecurityMiddleware, security_headers
from app.core.session import REQUEST_HEADER

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    print(f"[START] Starting {settings.PROJECT_NAME} in [{settings.ENVIRONMENT}] mode...")
    for item in settings.unconfigured_integrations():
        print(f"[CONFIG] Optional integration disabled - {item}")
    if settings.DEV_OTP_BYPASS:
        print("[WARNING] DEV_OTP_BYPASS is on: local signups skip WhatsApp verification.")
    await require_current_schema()

    async with AsyncSessionLocal() as db:
        await ensure_development_admin(db)
    # The tests call it themselves.
    alerts = None
    retention = None
    review_polling = None
    if settings.ENVIRONMENT != "test":
        retention = asyncio.create_task(google_review_sync.run_retention_cleanup())
    if (
        settings.ENVIRONMENT != "test"
        and settings.GOOGLE_REVIEW_SYNC_PILOT_ENABLED
        and settings.GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS
    ):
        review_polling = asyncio.create_task(google_review_sync.run_pilot_polling())
    if settings.WHATSAPP_NOTIFICATIONS_ENABLED and settings.ENVIRONMENT != "test":
        alerts = asyncio.create_task(whatsapp_outbox.run())
    yield
    for task in (alerts, retention, review_polling):
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
    # Shutdown actions
    print(f"[STOP] Shutting down {settings.PROJECT_NAME}...")


#: The API description is for development; a public server does not need to publish it.
PUBLISH_DOCS = settings.is_local

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if PUBLISH_DOCS else None,
    docs_url=f"{settings.API_V1_STR}/docs" if PUBLISH_DOCS else None,
    redoc_url=f"{settings.API_V1_STR}/redoc" if PUBLISH_DOCS else None,
    lifespan=lifespan,
)


def error_code(status_code: int) -> str:
    return {
        400: "BAD_REQUEST",
        401: "UNAUTHENTICATED",
        402: "PLAN_REQUIRED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
    }.get(status_code, "REQUEST_ERROR")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"detail": str(exc.detail)}
    after = getattr(exc, "after_response", None)  # See app.core.audit.after_response
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": detail.get("detail", "Request failed"),
            "code": detail.get("code", error_code(exc.status_code)),
            "fields": detail.get("fields"),
        },
        headers=exc.headers,
        background=BackgroundTask(after) if after else None,
    )


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    """PostgreSQL's error details quote the row, such as a review or an email address, so the
    error must not reach the server's own log."""
    # Some FastAPI versions leave out the prefix of the router.
    route = getattr(request.scope.get("route"), "path", "unknown route").removeprefix(settings.API_V1_STR)
    logger.error("Database error in %s %s: %s", request.method, route, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong. Please try again.", "code": "INTERNAL_ERROR", "fields": None},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    """Runs outside the middlewares, so the headers are added here. The error is still logged."""
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong. Please try again.", "code": "INTERNAL_ERROR", "fields": None},
        headers=security_headers(request.url.scheme),
    )


@app.exception_handler(GoogleError)
async def google_error_handler(request: Request, exc: GoogleError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code, "fields": None},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Request validation failed",
            "code": "VALIDATION_ERROR",
            # Without "input" and "ctx", which repeat what was sent: passwords, codes, tokens.
            "fields": [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()],
        },
    )

# CORS middleware for React frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    # Any local port during development; a server allows CORS_ORIGINS only.
    allow_origin_regex=(
        None if not settings.is_local else r"http://(localhost|127\.0\.0\.1)(:\d+)?"
    ),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    # The session cookie only changes something together with REQUEST_HEADER.
    allow_headers=["Content-Type", "Authorization", REQUEST_HEADER[0]],
)
# Added last, so it is the outermost and also covers the answers of the one above.
app.add_middleware(
    HttpSecurityMiddleware,
    docs_prefixes=(f"{settings.API_V1_STR}/docs", f"{settings.API_V1_STR}/redoc") if PUBLISH_DOCS else (),
)

# Register API Routers
app.include_router(health.router, prefix=settings.API_V1_STR)
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(plans.router, prefix=settings.API_V1_STR)
app.include_router(billing.router, prefix=settings.API_V1_STR)
app.include_router(offers.router, prefix=settings.API_V1_STR)
app.include_router(support.router, prefix=settings.API_V1_STR)
app.include_router(locations.router, prefix=settings.API_V1_STR)
app.include_router(settings_router.router, prefix=settings.API_V1_STR)
app.include_router(reviews.router, prefix=settings.API_V1_STR)
app.include_router(analytics.router, prefix=settings.API_V1_STR)
app.include_router(admin.router, prefix=settings.API_V1_STR)
app.include_router(google.router, prefix=settings.API_V1_STR)
# Twilio calls this without a session; it authenticates via X-Twilio-Signature.
app.include_router(webhooks.router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.PROJECT_NAME} API",
        "docs": f"{settings.API_V1_STR}/docs" if PUBLISH_DOCS else None,
        "health": f"{settings.API_V1_STR}/health",
    }

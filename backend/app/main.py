from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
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
    coupons,
    billing,
    support,
    offers,
    webhooks,
    google,
)
from app.core.bootstrap import ensure_development_admin
from app.core.google_client import GoogleError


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
    yield
    # Shutdown actions
    print(f"[STOP] Shutting down {settings.PROJECT_NAME}...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)


def error_code(status_code: int) -> str:
    return {
        400: "BAD_REQUEST",
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "VALIDATION_ERROR",
        429: "RATE_LIMITED",
    }.get(status_code, "REQUEST_ERROR")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"detail": str(exc.detail)}
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": detail.get("detail", "Request failed"),
            "code": detail.get("code", error_code(exc.status_code)),
            "fields": detail.get("fields"),
        },
        headers=exc.headers,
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
            "fields": jsonable_encoder(exc.errors()),
        },
    )

# CORS middleware for React frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    # Any local port during development; production allows CORS_ORIGINS only.
    allow_origin_regex=(
        None if settings.ENVIRONMENT.lower() == "production" else r"http://(localhost|127\.0\.0\.1)(:\d+)?"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers
app.include_router(health.router, prefix=settings.API_V1_STR)
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(plans.router, prefix=settings.API_V1_STR)
app.include_router(coupons.router, prefix=settings.API_V1_STR)
app.include_router(billing.router, prefix=settings.API_V1_STR)
app.include_router(offers.router, prefix=settings.API_V1_STR)
app.include_router(support.router, prefix=settings.API_V1_STR)
app.include_router(locations.router, prefix=settings.API_V1_STR)
app.include_router(settings_router.router, prefix=settings.API_V1_STR)
app.include_router(reviews.router, prefix=settings.API_V1_STR)
app.include_router(analytics.router, prefix=settings.API_V1_STR)
app.include_router(admin.router, prefix=settings.API_V1_STR)
app.include_router(google.router, prefix=settings.API_V1_STR)
# Twilio calls this without a bearer token; it authenticates via X-Twilio-Signature.
app.include_router(webhooks.router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.PROJECT_NAME} API",
        "docs": f"{settings.API_V1_STR}/docs",
        "health": f"{settings.API_V1_STR}/health",
    }

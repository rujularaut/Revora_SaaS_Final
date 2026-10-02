from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.core.config import settings
from app.core.database import engine, AsyncSessionLocal
from app.models.base import Base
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
)
from app.core.bootstrap import ensure_development_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    print(f"[START] Starting {settings.PROJECT_NAME} in [{settings.ENVIRONMENT}] mode...")
    async with engine.begin() as conn:
        # Create any new tables (support_tickets, billing_invoices, etc.)
        await conn.run_sync(Base.metadata.create_all)
        
        # Ensure newly added columns exist in existing PostgreSQL tables
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS current_plan_slug VARCHAR(50) DEFAULT 'starter';"))
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS billing_cycle VARCHAR(20) DEFAULT 'monthly';"))
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS subscription_status VARCHAR(50) DEFAULT 'trial';"))
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS subscription_renews_at TIMESTAMPTZ;"))
        await conn.execute(text("ALTER TABLE whatsapp_settings ADD COLUMN IF NOT EXISTS alert_template TEXT;"))

        # Phase 1 Gemini review metadata (all nullable for existing reviews).
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS ai_engine VARCHAR(50);"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS ai_model VARCHAR(100);"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS ai_tone VARCHAR(50);"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS ai_status VARCHAR(50);"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS ai_generated_at TIMESTAMPTZ;"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS sentiment_source VARCHAR(50);"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS sentiment_score FLOAT;"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS sentiment_confidence FLOAT;"))

        # WhatsApp YES / EDIT / SKIP approval flow (all additive and nullable-safe).
        # `whatsapp_review_alerts` itself is created by metadata.create_all above.
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS whatsapp_action VARCHAR(20);"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS action_status VARCHAR(20) DEFAULT 'WAITING';"))
        await conn.execute(text("ALTER TABLE reviews ADD COLUMN IF NOT EXISTS google_posting_status VARCHAR(30) DEFAULT 'NOT_CONNECTED';"))

        # Phase 1 Razorpay columns: `billing_invoices` predates this feature, so it is
        # patched here too (same convention as the columns above) for databases that have
        # not run the `b7d41c9f0a52` Alembic migration yet.
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS razorpay_order_id VARCHAR(100);"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS razorpay_payment_id VARCHAR(100);"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS razorpay_signature VARCHAR(255);"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS razorpay_method VARCHAR(50);"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS error_code VARCHAR(100);"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS error_description TEXT;"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS paid_at TIMESTAMPTZ;"))
        await conn.execute(text("ALTER TABLE billing_invoices ADD COLUMN IF NOT EXISTS amount_paise INTEGER;"))
        await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_billing_invoices_razorpay_order_id ON billing_invoices (razorpay_order_id);"))
        await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_billing_invoices_razorpay_payment_id ON billing_invoices (razorpay_payment_id);"))

        # Rename legacy owner columns to user columns if present
        await conn.execute(text("DO $$ BEGIN IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='businesses' AND column_name='owner_id') THEN ALTER TABLE businesses RENAME COLUMN owner_id TO user_id; END IF; END $$;"))
        await conn.execute(text("DO $$ BEGIN IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='reviews' AND column_name='owner_action') THEN ALTER TABLE reviews RENAME COLUMN owner_action TO user_action; END IF; END $$;"))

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
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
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
# Twilio calls this without a bearer token; it authenticates via X-Twilio-Signature.
app.include_router(webhooks.router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "message": f"Welcome to {settings.PROJECT_NAME} API",
        "docs": f"{settings.API_V1_STR}/docs",
        "health": f"{settings.API_V1_STR}/health",
    }

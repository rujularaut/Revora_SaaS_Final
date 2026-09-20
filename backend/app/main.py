"""
Revora SaaS — FastAPI Application (Engineer 2).

Application factory with:
  - CORS middleware for the Vite frontend
  - Custom exception handlers
  - Router registration (billing, admin)
  - Lifespan handler for DB engine lifecycle
"""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import Base, engine
from app.core.exceptions import register_exception_handlers
from app.routers import admin, billing

# Import all models so Base.metadata.create_all creates their tables
import app.models.subscription  # noqa: F401
import app.models.user  # noqa: F401
import app.models.business  # noqa: F401


# ── Lifespan ──────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """
    Startup / shutdown lifecycle.

    On startup:  create all tables (dev convenience — use Alembic in prod).
    On shutdown: dispose of the async engine connection pool.
    """
    # Create tables if they don't exist (dev only).
    # In production, rely on Alembic migrations instead.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


# ── App factory ───────────────────────────────────────────────
def create_app() -> FastAPI:
    """Build and return the configured FastAPI application."""

    app = FastAPI(
        title=settings.APP_NAME,
        description=(
            "Backend API for Revora — automated Google Business Profile "
            "review management for local businesses."
        ),
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ── CORS ──────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",   # Vite dev server
            "http://localhost:8080",   # Alt dev port
            "http://localhost:3000",   # Common React port
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Exception handlers ────────────────────────────────────
    register_exception_handlers(app)

    # ── Routers ───────────────────────────────────────────────
    app.include_router(billing.router)
    app.include_router(admin.router)

    # ── Health check ──────────────────────────────────────────
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "healthy", "service": settings.APP_NAME}

    return app


# Module-level app instance for `uvicorn app.main:app`
app = create_app()

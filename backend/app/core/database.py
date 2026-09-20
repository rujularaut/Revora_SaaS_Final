"""
Revora SaaS — Async Database Engine & Session.

Provides:
  - `engine`       : the async SQLAlchemy engine
  - `AsyncSessionLocal` : session factory
  - `get_db()`     : FastAPI dependency yielding an AsyncSession
  - `Base`         : temporary declarative base (will be replaced by Eng 1's shared Base)
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

# ── Engine ────────────────────────────────────────────────────
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_pre_ping=True,
)

# ── Session factory ───────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ── Declarative Base ──────────────────────────────────────────
# TODO: Replace with Engineer 1's shared Base once it is pushed.
class Base(DeclarativeBase):
    """Temporary declarative base for Eng 2 models."""

    pass


# ── FastAPI dependency ────────────────────────────────────────
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session, auto-closing on exit."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()

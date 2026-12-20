from pathlib import Path
from typing import AsyncGenerator

from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from app.core.config import ConfigurationError, settings

# Create Async SQLAlchemy Engine with asyncpg driver
# echo=True logs generated SQL statements during development
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=(settings.ENVIRONMENT == "development"),
    hide_parameters=True,  # Never write password hashes or encrypted tokens to the logs
    future=True,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,  # Tests connection health before using from pool
)

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an async database session per request
    and automatically closes it upon completion or rollback on error.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def require_current_schema() -> None:
    """Refuse to start on an outdated database. Only Alembic changes the schema."""
    scripts = ScriptDirectory(str(Path(__file__).resolve().parents[2] / "alembic"))
    async with engine.connect() as connection:
        applied = await connection.run_sync(lambda c: MigrationContext.configure(c).get_current_heads())
    if set(applied) != set(scripts.get_heads()):
        raise ConfigurationError(
            "The database schema does not match this version of the backend. "
            "Run `alembic upgrade head` inside backend/, then start again."
        )

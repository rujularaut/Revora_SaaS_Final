import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.core.database import get_db
from app.core.config import settings
from app.schemas.health import HealthCheckResponse

router = APIRouter(prefix="/health", tags=["Health & Status"])


@router.get("", response_model=HealthCheckResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    Health check endpoint that verifies API uptime and async database connectivity.
    """
    db_status = "unhealthy"
    detail = None
    try:
        # Run a lightweight query to test PostgreSQL connection
        result = await db.execute(text("SELECT 1"))
        if result.scalar() == 1:
            db_status = "connected"
    except Exception as exc:
        db_status = "disconnected"
        # Public endpoint: driver errors can name hosts and users, so only log the type.
        logging.getLogger(__name__).error("Database health check failed: %s", type(exc).__name__)
        detail = "The database is not reachable."

    return HealthCheckResponse(
        status="ok" if db_status == "connected" else "degraded",
        environment=settings.ENVIRONMENT,
        database=db_status,
        timestamp=datetime.now(timezone.utc).isoformat(),
        detail=detail,
    )

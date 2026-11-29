from pydantic import BaseModel
from typing import Optional


class HealthCheckResponse(BaseModel):
    status: str
    environment: str
    database: str
    timestamp: str
    detail: Optional[str] = None

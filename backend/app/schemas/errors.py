from typing import Any, Optional

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str
    code: str = "REQUEST_ERROR"
    fields: Optional[Any] = None
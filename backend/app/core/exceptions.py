"""
Revora SaaS — Custom Exception Handling.

Provides a unified error format for all API responses:
    {"detail": "Human-readable message", "code": "MACHINE_READABLE_CODE"}
"""

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse


def coded_error(status_code: int, code: str, detail: str) -> HTTPException:
    """An error with a stable code for the frontend. app/main.py turns it into the answer."""
    return HTTPException(status_code=status_code, detail={"detail": detail, "code": code})


class RevoraException(Exception):
    """
    Base exception for all Revora business-logic errors.

    Raise this anywhere in the application to return a standardised
    JSON error to the client.

    Usage:
        raise RevoraException(
            status_code=404,
            detail="Plan not found",
            code="PLAN_NOT_FOUND",
        )
    """

    def __init__(
        self,
        status_code: int = 400,
        detail: str = "An error occurred",
        code: str = "BAD_REQUEST",
    ) -> None:
        self.status_code = status_code
        self.detail = detail
        self.code = code
        super().__init__(detail)


async def revora_exception_handler(
    _request: Request, exc: RevoraException
) -> JSONResponse:
    """Convert a RevoraException into the standard JSON error envelope."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all custom exception handlers on the FastAPI app."""
    app.add_exception_handler(RevoraException, revora_exception_handler)  # type: ignore[arg-type]

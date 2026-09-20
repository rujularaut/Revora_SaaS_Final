"""
Revora SaaS — Security Dependencies.

Provides authentication/authorization guards for FastAPI route injection.

Currently uses a **mock** admin guard so Eng 2 can build protected
routes without waiting for Eng 1's JWT infrastructure.
"""

from fastapi import Depends, Request

# ── Mock Admin User Schema ────────────────────────────────────
# A plain dict is fine for now; swap to a Pydantic model later.
MockAdminUser = dict[str, object]

_MOCK_ADMIN: MockAdminUser = {
    "id": 1,
    "email": "admin@revora.in",
    "role": "admin",
}


async def require_admin(request: Request) -> MockAdminUser:  # noqa: ARG001
    """
    **MOCK** admin authentication dependency.

    Always returns a hardcoded admin user. Replace with real JWT
    validation once Engineer 1 pushes the auth module.

    Usage in a route::

        @router.post("/admin/plans")
        async def create_plan(
            admin: MockAdminUser = Depends(require_admin),
            ...
        ):

    TODO: Replace with real JWT validation:
        1. Extract Bearer token from ``Authorization`` header.
        2. Decode & verify using ``python-jose``.
        3. Query the User table to confirm ``role == "admin"``.
        4. Raise ``RevoraException(401, ...)`` on failure.
    """
    return _MOCK_ADMIN

"""The dependency for every endpoint that needs a running trial or plan."""
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.subscription import Entitlement, get_entitlement, no_access_error
from app.models.user import User
from app.routers.auth import get_current_user


async def current_entitlement(
    current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> Entitlement:
    return await get_entitlement(db, current_user)


async def require_plan(entitlement: Entitlement = Depends(current_entitlement)) -> Entitlement:
    if not entitlement.has_access:
        raise no_access_error(entitlement)
    return entitlement

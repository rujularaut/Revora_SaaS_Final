from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.user import User, UserRole


async def ensure_development_admin(db: AsyncSession) -> None:
    """Create the local portal administrator once, without enabling this in production."""
    if settings.ENVIRONMENT.lower() == "production":
        return

    email = settings.ADMIN_EMAIL.strip().lower()
    result = await db.execute(select(User).where(User.email == email))
    admin = result.scalar_one_or_none()

    if admin:
        changed = False
        if admin.role != UserRole.ADMIN:
            admin.role = UserRole.ADMIN
            changed = True
        if not admin.is_active:
            admin.is_active = True
            changed = True
        if changed:
            await db.commit()
        return

    db.add(User(
        email=email,
        hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
        full_name="Revora Administrator",
        country="India",
        role=UserRole.ADMIN,
        is_active=True,
        is_verified=True,
    ))
    await db.commit()
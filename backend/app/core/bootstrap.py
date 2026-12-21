from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.user import User, UserRole


async def ensure_development_admin(db: AsyncSession) -> None:
    """Create the local portal administrator once, without enabling this in production."""
    if not settings.is_local:
        return

    email = settings.ADMIN_EMAIL.strip().lower()
    if not email:
        print("[CONFIG] No admin account created: set ADMIN_EMAIL and ADMIN_PASSWORD in backend/.env.")
        return
    result = await db.execute(select(User).where(User.email == email))
    admin = result.scalar_one_or_none()

    if admin:
        if admin.role != UserRole.ADMIN:
            # Anyone can sign up with this address, so an existing account is never promoted.
            print("[WARNING] ADMIN_EMAIL belongs to an ordinary account. No admin account was created.")
        elif not admin.is_active:
            admin.is_active = True
            await db.commit()
        return

    if not settings.ADMIN_PASSWORD:
        print("[CONFIG] No admin account created: set ADMIN_EMAIL and ADMIN_PASSWORD in backend/.env.")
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
    try:
        await db.commit()
    except IntegrityError:
        # Another worker starting at the same moment created it first.
        await db.rollback()

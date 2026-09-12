from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.routers.auth import get_current_user
from app.models.user import User
from app.models.settings import AISettings, WhatsAppSettings
from app.schemas.settings import (
    AISettingsUpdate,
    AISettingsResponse,
    WhatsAppSettingsUpdate,
    WhatsAppSettingsResponse,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("/ai", response_model=AISettingsResponse)
async def get_ai_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get AI voice, brand instructions, and automation settings for the business.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(AISettings).where(AISettings.business_id == business.id)
    result = await db.execute(stmt)
    settings = result.scalar_one_or_none()

    if not settings:
        settings = AISettings(
            business_id=business.id,
            default_tone="Warm",
            custom_instructions="Always thank customers warmly, keep replies short, and mention our business name.",
            language_preference="Auto-detect",
            automation_mode="Safe",
        )
        db.add(settings)
        await db.commit()
        await db.refresh(settings)

    return settings


@router.put("/ai", response_model=AISettingsResponse)
async def update_ai_settings(
    req: AISettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update AI voice, tone, and brand instructions.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(AISettings).where(AISettings.business_id == business.id)
    result = await db.execute(stmt)
    settings = result.scalar_one_or_none()

    if not settings:
        settings = AISettings(business_id=business.id)
        db.add(settings)

    if req.default_tone is not None:
        settings.default_tone = req.default_tone
    if req.custom_instructions is not None:
        settings.custom_instructions = req.custom_instructions
    if req.language_preference is not None:
        settings.language_preference = req.language_preference
    if req.automation_mode is not None:
        settings.automation_mode = req.automation_mode

    await db.commit()
    await db.refresh(settings)
    return settings


@router.get("/whatsapp", response_model=WhatsAppSettingsResponse)
async def get_whatsapp_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get WhatsApp alert preferences.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(WhatsAppSettings).where(WhatsAppSettings.business_id == business.id)
    result = await db.execute(stmt)
    settings = result.scalar_one_or_none()

    if not settings:
        settings = WhatsAppSettings(
            business_id=business.id,
            phone_number=current_user.phone or "+91 98xxx 12345",
            channel="WhatsApp",
            frequency="Instant",
        )
        db.add(settings)
        await db.commit()
        await db.refresh(settings)

    return settings


@router.put("/whatsapp", response_model=WhatsAppSettingsResponse)
async def update_whatsapp_settings(
    req: WhatsAppSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update WhatsApp phone and frequency.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")

    stmt = select(WhatsAppSettings).where(WhatsAppSettings.business_id == business.id)
    result = await db.execute(stmt)
    settings = result.scalar_one_or_none()

    if not settings:
        settings = WhatsAppSettings(business_id=business.id)
        db.add(settings)

    if req.phone_number is not None:
        settings.phone_number = req.phone_number
    if req.channel is not None:
        settings.channel = req.channel
    if req.frequency is not None:
        settings.frequency = req.frequency

    await db.commit()
    await db.refresh(settings)
    return settings

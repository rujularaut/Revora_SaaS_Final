from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings as config
from app.core.database import get_db
from app.core.exceptions import coded_error
from app.core.ai import generate_ai_reply
from app.core import phone_verification
from app.core.rate_limit import enforce, enforce_ai
from app.core.whatsapp import normalize_phone_number, send_whatsapp_alert
from app.routers.auth import get_current_user
from app.routers.plan_access import require_plan
from app.models.user import User
from app.models.business import Business
from app.models.settings import AISettings, WhatsAppSettings
from app.schemas.settings import (
    AISettingsUpdate,
    AISettingsResponse,
    WhatsAppSettingsUpdate,
    WhatsAppSettingsResponse,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


class UpdateBusinessRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    category: Optional[str] = Field(default=None, max_length=100)
    address: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    website: Optional[str] = Field(default=None, max_length=255)


class AIPreviewRequest(BaseModel):
    tone: str = Field(default="Warm", max_length=50)
    review_text: str = Field(max_length=5000, default="The ambience was great and the food was delicious! Service was slightly slow though.")
    reviewer_name: str = Field(default="Rahul Sharma", max_length=255)
    rating: int = Field(default=4, ge=1, le=5)
    custom_instructions: Optional[str] = Field(default=None, max_length=2000)
    language_preference: Optional[str] = Field(default="Auto-detect", max_length=50)


class WhatsAppTestRequest(BaseModel):
    phone_number: str = Field(min_length=5, max_length=50)
    sample_text: Optional[str] = Field(
        default="Hello! This is a test alert from TickReply for your Google Reviews.", max_length=4000
    )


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


@router.post("/ai/preview", dependencies=[Depends(require_plan)])
async def preview_ai_generation(
    req: AIPreviewRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Generate a dynamic AI reply preview based on current tone settings and sample review.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        raise HTTPException(status_code=400, detail="No business associated with this user.")
    await enforce_ai(business.id)
    biz_name = business.name
    result = await generate_ai_reply(
        review_text=req.review_text,
        rating=req.rating,
        customer_name=req.reviewer_name,
        tone=req.tone,
        business_name=biz_name,
        custom_instructions=req.custom_instructions,
        language_preference=req.language_preference,
    )

    return {
        "reviewer_name": req.reviewer_name,
        "tone": req.tone,
        "generated_draft": result["reply"],
        # "fallback": AI was not available, and this is a standard template.
        "ai_status": result.get("status"),
    }


def _whatsapp_response(row: WhatsAppSettings) -> WhatsAppSettingsResponse:
    response = WhatsAppSettingsResponse.model_validate(row)
    response.alerts_available = config.WHATSAPP_NOTIFICATIONS_ENABLED
    return response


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
            phone_number=current_user.phone,
            channel="WhatsApp",
            frequency="Instant",
        )
        db.add(settings)
        await db.commit()
        await db.refresh(settings)

    return _whatsapp_response(settings)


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
        # Whoever holds this phone can approve replies, and alerts of two businesses on one
        # phone get mixed up, so the number must have been proven with a code.
        settings.phone_number = (
            await phone_verification.require_verified(
                db, req.phone_number, req.phone_verification_token, current_user.phone, settings.phone_number
            )
            if req.phone_number.strip()
            else None
        )
    if req.channel is not None:
        settings.channel = req.channel
    if req.frequency is not None:
        settings.frequency = req.frequency
    if req.alert_template is not None:
        settings.alert_template = req.alert_template
    if req.alerts_enabled is True:
        phone = normalize_phone_number(settings.phone_number)
        if phone is None:
            raise coded_error(422, "ALERT_PHONE_MISSING", "Save a WhatsApp number first, then turn alerts on.")
        if settings.opted_in_phone != phone:
            settings.opted_in_phone, settings.opted_in_at = phone, datetime.now(timezone.utc)
    elif req.alerts_enabled is False:
        settings.opted_in_phone = settings.opted_in_at = None

    await db.commit()
    await db.refresh(settings)
    return _whatsapp_response(settings)


@router.post("/whatsapp/test", dependencies=[Depends(require_plan)])
async def send_test_whatsapp(
    req: WhatsAppTestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Dispatch a real test WhatsApp alert through the configured Twilio sender.

    The response keys `success`, `message`, `phone` and `status` are kept for the
    existing frontend. `success` is true only when the sender reports a real send;
    simulator, validation and provider errors always report `success: false`.
    """
    # Only to the user's own numbers; otherwise this would message anyone on our account.
    saved = await db.execute(
        select(WhatsAppSettings.phone_number).where(
            WhatsAppSettings.business_id.in_([b.id for b in current_user.businesses])
        )
    )
    own = {normalize_phone_number(n) for n in (current_user.phone, *saved.scalars())} - {None}
    if normalize_phone_number(req.phone_number) not in own:
        raise HTTPException(status_code=400, detail="Verify and save this phone number before testing it.")
    if not config.WHATSAPP_NOTIFICATIONS_ENABLED:
        raise coded_error(503, "WHATSAPP_DISABLED", "WhatsApp messages are not available yet, so nothing was sent.")
    await enforce(("whatsapp-test", str(current_user.id), 5, 3600))

    sample_text = req.sample_text or (
        "Hello! This is a test alert from TickReply for your Google Reviews."
    )
    result = await send_whatsapp_alert(
        recipient_phone=req.phone_number,
        message_body=sample_text,
        # Used when the alert template is configured, which is then what gets tested.
        content_variables={"1": "Test location", "2": "Test customer", "3": "1", "4": "Test review", "5": "Test reply"},
    )

    status_value = result.get("status")
    delivered = status_value == "sent"

    if delivered:
        message = f"WhatsApp accepted the test message for {result.get('recipient')}. It should arrive shortly."
    else:
        # The exact reason names server settings; it is in the server log.
        message = "WhatsApp did not confirm the test message, so it may not arrive."

    return {
        "success": delivered,
        "message": message,
        "phone": result.get("recipient") or req.phone_number,
        "status": status_value,
        "provider": result.get("provider"),
        "sid": result.get("sid"),
        "detail": message,
    }


@router.put("/business")
async def update_business_profile(
    req: UpdateBusinessRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Update primary business profile details in PostgreSQL.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    if not business:
        business = Business(
            name=req.name or "My Business",
            category=req.category or "Restaurant",
            user_id=current_user.id,
        )
        db.add(business)

    if req.name is not None:
        business.name = req.name.strip()
    if req.category is not None:
        business.category = req.category.strip()

    await db.commit()
    await db.refresh(business)

    return {
        "id": business.id,
        "name": business.name,
        "category": business.category,
        "message": "Business profile updated successfully.",
    }

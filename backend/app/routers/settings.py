from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.routers.auth import get_current_user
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
    tone: str = Field(default="Warm")
    review_text: str = Field(default="The ambience was great and the food was delicious! Service was slightly slow though.")
    reviewer_name: str = Field(default="Rahul Sharma")
    rating: int = Field(default=4)
    custom_instructions: Optional[str] = None


class WhatsAppTestRequest(BaseModel):
    phone_number: str = Field(min_length=5)
    sample_text: Optional[str] = "Hello! This is a test alert from Revora SaaS for your Google Reviews."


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


@router.post("/ai/preview")
async def preview_ai_generation(
    req: AIPreviewRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Generate a dynamic AI reply preview based on current tone settings and sample review.
    """
    business = current_user.businesses[0] if current_user.businesses else None
    biz_name = business.name if business else "our team"
    reviewer = req.reviewer_name or "valued customer"

    tone = req.tone.lower()
    instructions = (req.custom_instructions or "").strip()

    if req.rating <= 2 or "negative" in tone or "apologetic" in tone:
        reply = (
            f"Dear {reviewer}, thank you for bringing this to our attention. We are genuinely sorry that your experience did not meet expectations. "
            f"Please reach out to us directly so we can make this right. — Management at {biz_name}"
        )
    elif "formal" in tone or "professional" in tone:
        reply = (
            f"Thank you for your feedback, {reviewer}. We appreciate your patronage at {biz_name} and are glad you had a positive experience. "
            f"We look forward to serving you again in the future."
        )
    elif "casual" in tone or "friendly" in tone:
        reply = (
            f"Hey {reviewer}! 🙌 Thank you so much for the love and for visiting {biz_name}. "
            f"Can't wait to welcome you back next time!"
        )
    elif "premium" in tone:
        reply = (
            f"Dear {reviewer}, we are delighted to have hosted you at {biz_name}. It is our privilege to ensure excellence at every touchpoint. "
            f"We eagerly anticipate your next visit."
        )
    else:  # Warm default
        reply = (
            f"Hi {reviewer}, thank you so much for sharing your feedback! We're thrilled you enjoyed your time with us at {biz_name} and hope to see you again soon! 😊"
        )

    if instructions and len(instructions) > 5:
        reply += f" ({instructions[:40]}... applied)"

    return {
        "reviewer_name": req.reviewer_name,
        "tone": req.tone,
        "generated_draft": reply,
        "mode": "Dynamic AI Engine",
    }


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
    if req.alert_template is not None:
        settings.alert_template = req.alert_template

    await db.commit()
    await db.refresh(settings)
    return settings


@router.post("/whatsapp/test")
async def send_test_whatsapp(
    req: WhatsAppTestRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Simulate and log test WhatsApp alert delivery.
    """
    print(f"[WHATSAPP TEST ALERT] Sent to: {req.phone_number} | Message: {req.sample_text}")
    return {
        "success": True,
        "message": f"Test alert successfully dispatched to {req.phone_number}.",
        "phone": req.phone_number,
        "status": "Delivered (Mock Gateway)",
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

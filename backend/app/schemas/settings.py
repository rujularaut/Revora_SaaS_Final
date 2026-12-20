from pydantic import BaseModel
from typing import Optional


class AISettingsUpdate(BaseModel):
    default_tone: Optional[str] = None
    custom_instructions: Optional[str] = None
    language_preference: Optional[str] = None
    automation_mode: Optional[str] = None


class AISettingsResponse(BaseModel):
    id: int
    business_id: int
    default_tone: str
    custom_instructions: str
    language_preference: str
    automation_mode: str

    class Config:
        from_attributes = True


class WhatsAppSettingsUpdate(BaseModel):
    phone_number: Optional[str] = None
    # Required when `phone_number` is neither the account's nor the saved alert number.
    phone_verification_token: Optional[str] = None
    channel: Optional[str] = None
    frequency: Optional[str] = None
    alert_template: Optional[str] = None


class WhatsAppSettingsResponse(BaseModel):
    id: int
    business_id: int
    phone_number: Optional[str] = None
    channel: str
    frequency: str
    alert_template: Optional[str] = None

    class Config:
        from_attributes = True

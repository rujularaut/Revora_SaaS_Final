from pydantic import BaseModel, Field
from typing import Optional


class AISettingsUpdate(BaseModel):
    default_tone: Optional[str] = Field(default=None, max_length=50)
    custom_instructions: Optional[str] = Field(default=None, max_length=2000)
    language_preference: Optional[str] = Field(default=None, max_length=50)
    automation_mode: Optional[str] = Field(default=None, max_length=50)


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
    phone_number: Optional[str] = Field(default=None, max_length=50)
    # Required when `phone_number` is neither the account's nor the saved alert number.
    phone_verification_token: Optional[str] = None
    channel: Optional[str] = Field(default=None, max_length=50)
    frequency: Optional[str] = Field(default=None, max_length=50)
    alert_template: Optional[str] = Field(default=None, max_length=2000)


class WhatsAppSettingsResponse(BaseModel):
    id: int
    business_id: int
    phone_number: Optional[str] = None
    channel: str
    frequency: str
    alert_template: Optional[str] = None

    class Config:
        from_attributes = True

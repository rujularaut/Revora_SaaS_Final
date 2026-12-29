from datetime import datetime

from pydantic import BaseModel, Field
from typing import Annotated, Optional

from app.core.gemini_client import CANONICAL_TONES
from app.schemas.location import AUTO_REPLY_MODES
from app.schemas.text import Storable

#: What src/pages/user/AIReplies.tsx offers. app/routers/settings.py checks them; a value that is
#: already stored may stay, because earlier versions also offered Hindi and Hinglish.
AI_TONES = CANONICAL_TONES
AI_LANGUAGES = ("English", "Auto-detect")
AI_MODES = AUTO_REPLY_MODES


class AISettingsUpdate(BaseModel):
    default_tone: Optional[str] = Field(default=None, max_length=50)
    custom_instructions: Optional[Annotated[str, Storable]] = Field(default=None, max_length=2000)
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
    channel: Optional[Annotated[str, Storable]] = Field(default=None, max_length=50)
    frequency: Optional[Annotated[str, Storable]] = Field(default=None, max_length=50)
    alert_template: Optional[Annotated[str, Storable]] = Field(default=None, max_length=2000)
    # True: the customer agrees to alerts on the number that is saved with this request.
    alerts_enabled: Optional[bool] = None


class WhatsAppSettingsResponse(BaseModel):
    id: int
    business_id: int
    phone_number: Optional[str] = None
    channel: str
    frequency: str
    alert_template: Optional[str] = None
    alerts_enabled: bool = False
    opted_in_at: Optional[datetime] = None
    # False: no message is sent at the moment, whatever the customer chose.
    alerts_available: bool = False

    class Config:
        from_attributes = True

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional


class UserSignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=50)
    country: Optional[str] = Field(default="India", max_length=100)
    business_name: str = Field(min_length=2, max_length=255)
    business_category: Optional[str] = Field(default="Restaurant", max_length=100)

    @field_validator("full_name", "business_name", "country", "business_category")
    @classmethod
    def reject_blank_text(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("This field cannot be blank")
        return value.strip() if value is not None else value

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value and value.strip() else None


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    country: Optional[str] = Field(default=None, max_length=100)


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    country: Optional[str] = None
    role: str
    business_name: Optional[str] = None
    business_category: Optional[str] = None
    current_plan_slug: Optional[str] = "starter"
    billing_cycle: Optional[str] = "monthly"
    subscription_status: Optional[str] = "trial"
    subscription_renews_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class SendOTPRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=50)


class VerifyOTPRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=50)
    otp: str = Field(min_length=4, max_length=10)


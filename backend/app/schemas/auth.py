from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Annotated, Optional

from pydantic import AfterValidator

from app.core.security import MAX_PASSWORD_BYTES
from app.schemas.text import Storable


def _fits_bcrypt(value: str) -> str:
    if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes long")
    return value


NewPassword = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_fits_bcrypt)]


class UserSignupBase(BaseModel):
    full_name: Annotated[str, Storable] = Field(min_length=2, max_length=255)
    email: EmailStr
    password: NewPassword
    phone: str = Field(min_length=5, max_length=50)
    country: Optional[Annotated[str, Storable]] = Field(default="India", max_length=100)
    business_name: Annotated[str, Storable] = Field(min_length=2, max_length=255)
    business_category: Optional[Annotated[str, Storable]] = Field(default="Restaurant", max_length=100)

    @field_validator("full_name", "business_name", "country", "business_category")
    @classmethod
    def reject_blank_text(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("This field cannot be blank")
        return value.strip() if value is not None else value


class UserSignupRequest(UserSignupBase):
    # Returned by /auth/verify-otp; proves this phone number was verified.
    phone_verification_token: str = Field(min_length=20, max_length=100)
    # Required once the documents are published: see /auth/signup-status.
    accepted_documents: bool = False


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    # False: the browser forgets the session when it is closed.
    remember_me: bool = True


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    new_password: NewPassword


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: NewPassword


class UpdateProfileRequest(BaseModel):
    full_name: Optional[Annotated[str, Storable]] = Field(default=None, min_length=2, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    # Required when `phone` differs from the current number.
    phone_verification_token: Optional[str] = Field(default=None, max_length=100)
    country: Optional[Annotated[str, Storable]] = Field(default=None, max_length=100)


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    country: Optional[str] = None
    role: str
    business_name: Optional[str] = None
    business_category: Optional[str] = None

    class Config:
        from_attributes = True


class SessionResponse(BaseModel):
    """The session itself is only in the cookie, where scripts cannot read it."""
    user: UserResponse


class SendOTPRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=50)


class VerifyOTPRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=50)
    otp: str = Field(min_length=4, max_length=10)


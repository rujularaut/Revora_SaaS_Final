from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "TickReply SaaS Backend"
    API_V1_STR: str = "/api/v1"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://revora:revorapass@localhost:5433/revora_db"

    # JWT Security
    SECRET_KEY: str = "revora_super_secret_jwt_key_development_only_change_in_production_987654321"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # Development portal account
    ADMIN_EMAIL: str = "admin@revora.ai"
    ADMIN_PASSWORD: str = "RevoraAdmin123!"

    # Frontend URL for password reset links & email redirection
    FRONTEND_URL: str = "http://localhost:5173"

    # SMTP Email Settings (Optional - leave empty for development console mode)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    EMAILS_FROM_EMAIL: str = "no-reply@revora.ai"
    EMAILS_FROM_NAME: str = "TickReply AI"

    # Plug-and-Play API Keys (Optional - dynamic fallbacks applied if omitted)
    OPENAI_API_KEY: Optional[str] = None
    # GEMINI_API_KEY is server-side only: it is never returned by any API response.
    GEMINI_API_KEY: Optional[str] = None
    # Gemini AI (Phase 1). The default is a specific stable model id (not the
    # auto-updating `gemini-flash-latest` alias) so behaviour cannot shift silently.
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: int = 20
    GEMINI_TEMPERATURE: float = 0.7
    TWILIO_ACCOUNT_SID: Optional[str] = None
    TWILIO_AUTH_TOKEN: Optional[str] = None
    TWILIO_WHATSAPP_NUMBER: Optional[str] = None
    # Optional Twilio WhatsApp extras. Both may stay blank for sandbox testing.
    # TWILIO_CONTENT_SID: approved WhatsApp template, required outside the 24-hour window.
    # TWILIO_MESSAGING_SERVICE_SID: send from a Messaging Service instead of TWILIO_WHATSAPP_NUMBER.
    TWILIO_CONTENT_SID: Optional[str] = None
    TWILIO_MESSAGING_SERVICE_SID: Optional[str] = None
    # Inbound WhatsApp webhook (YES / EDIT / SKIP approval flow).
    # Validate the X-Twilio-Signature on the inbound webhook. Keep this true outside
    # local development; set it to false only to drive the webhook from a local script.
    TWILIO_WEBHOOK_VALIDATE: bool = True
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None

    # Razorpay Payments (Phase 1 - INR checkout only).
    # These credentials are server-side only: never expose KEY_SECRET / WEBHOOK_SECRET to the client.
    RAZORPAY_KEY_ID: Optional[str] = None
    RAZORPAY_KEY_SECRET: Optional[str] = None
    RAZORPAY_WEBHOOK_SECRET: Optional[str] = None

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://localhost:8080",
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.ENVIRONMENT.lower() == "production":
            if self.SECRET_KEY.startswith("revora_super_secret_jwt_key_development_only"):
                raise ValueError("SECRET_KEY must be replaced before production startup")
            if self.ADMIN_PASSWORD == "RevoraAdmin123!":
                raise ValueError("ADMIN_PASSWORD must be replaced before production startup")
        return self


settings = Settings()

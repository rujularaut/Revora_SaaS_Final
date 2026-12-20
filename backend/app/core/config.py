from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError
from pydantic import ValidationError, field_validator, model_validator

# Always backend/.env, regardless of the directory the process is started from.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# Values that have been committed to this repository are public, so they are never
# acceptable as real secrets. The first is the prefix used by .env.example.
PLACEHOLDER_PREFIX = "replace-with-"
PUBLIC_SECRET_KEY_PREFIX = "revora_super_secret_jwt_key_development_only"
PUBLIC_ADMIN_PASSWORD = "RevoraAdmin123!"


class ConfigurationError(RuntimeError):
    """Raised at startup when backend/.env is incomplete. Never contains values."""


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "TickReply SaaS Backend"
    API_V1_STR: str = "/api/v1"

    # Database (required - no default, so a missing value fails at startup)
    DATABASE_URL: str

    # JWT Security (required - no default, so a missing value fails at startup)
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # Development portal account. Without ADMIN_PASSWORD no administrator is seeded.
    ADMIN_EMAIL: str = "admin@revora.ai"
    ADMIN_PASSWORD: Optional[str] = None

    # Frontend URL for password reset links & email redirection
    FRONTEND_URL: str = "http://localhost:5173"

    # SMTP Email Settings (Optional - leave empty for development console mode)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    EMAILS_FROM_EMAIL: str = "no-reply@revora.ai"
    EMAILS_FROM_NAME: str = "TickReply AI"

    # TEMPORARY, local development only: see app/core/dev_otp_bypass.py.
    DEV_OTP_BYPASS: bool = False

    # Google Business Profile connection (server-side only).
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    # Fernet key(s), comma separated: the first encrypts, all of them can decrypt.
    GOOGLE_TOKEN_ENCRYPTION_KEY: Optional[str] = None
    # Must match the Google Cloud Console exactly. Defaults to FRONTEND_URL plus "/".
    GOOGLE_REDIRECT_URI: Optional[str] = None
    # True while the OAuth consent screen is in "Testing": refresh tokens last 7 days.
    GOOGLE_OAUTH_TESTING_MODE: bool = True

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
    # Approved authentication template for signup codes; variable {{1}} is the code.
    TWILIO_OTP_CONTENT_SID: Optional[str] = None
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
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        hide_input_in_errors=True,  # Never echo secrets in validation errors
    )

    @field_validator("DATABASE_URL", "SECRET_KEY")
    @classmethod
    def require_value(cls, value: str) -> str:
        value = value.strip()
        if not value or value.startswith(PLACEHOLDER_PREFIX):
            raise ValueError("is required but is empty or still a placeholder")
        return value

    @field_validator("DATABASE_URL")
    @classmethod
    def require_asyncpg_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("must start with postgresql+asyncpg://")
        return value

    @field_validator("ADMIN_PASSWORD")
    @classmethod
    def blank_admin_password_is_unset(cls, value: Optional[str]) -> Optional[str]:
        if not value or not value.strip() or value.startswith(PLACEHOLDER_PREFIX):
            return None
        return value

    @field_validator("FRONTEND_URL")
    @classmethod
    def require_web_address(cls, value: str) -> str:
        if not value.strip().startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return value.strip()

    @field_validator("GOOGLE_TOKEN_ENCRYPTION_KEY")
    @classmethod
    def require_fernet_keys(cls, value: Optional[str]) -> Optional[str]:
        for key in (value or "").split(","):
            if key.strip():
                try:
                    Fernet(key.strip())
                except ValueError:
                    raise ValueError("is not a valid Fernet key; see .env.example") from None
        return value

    @property
    def is_explicit_development(self) -> bool:
        """ENVIRONMENT was really set to development, not just left at its default."""
        return "ENVIRONMENT" in self.model_fields_set and self.ENVIRONMENT.lower() == "development"

    @model_validator(mode="after")
    def refuse_bypass_outside_development(self):
        if self.DEV_OTP_BYPASS and not self.is_explicit_development:
            raise ValueError("DEV_OTP_BYPASS is only allowed when ENVIRONMENT is explicitly set to development")
        return self

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.ENVIRONMENT.lower() == "production":
            if self.SECRET_KEY.startswith(PUBLIC_SECRET_KEY_PREFIX):
                raise ValueError("SECRET_KEY must be replaced before production startup")
            if self.ADMIN_PASSWORD == PUBLIC_ADMIN_PASSWORD:
                raise ValueError("ADMIN_PASSWORD must be replaced before production startup")
            # Password reset links and the Google redirect are built from this address.
            url = urlsplit(self.FRONTEND_URL)
            if url.scheme != "https" or url.hostname in (None, "localhost", "127.0.0.1"):
                raise ValueError("FRONTEND_URL must be the public https:// address in production")
        return self

    def unconfigured_integrations(self) -> List[str]:
        """Describe optional integrations that are off, by variable name only."""
        groups = {
            "Google Business Profile": [
                "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_TOKEN_ENCRYPTION_KEY",
            ],
            "Password reset email": ["SMTP_USER", "SMTP_PASSWORD"],
            "Gemini AI": ["GEMINI_API_KEY"],
            "Twilio WhatsApp (also required for signup codes)": ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"],
            "Razorpay": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET"],
        }

        def is_blank(name: str) -> bool:
            return not (getattr(self, name) or "").strip()

        report = []
        for label, names in groups.items():
            missing = [name for name in names if is_blank(name)]
            if label.startswith("Twilio") and all(
                is_blank(n) for n in ("TWILIO_WHATSAPP_NUMBER", "TWILIO_MESSAGING_SERVICE_SID")
            ):
                missing.append("TWILIO_WHATSAPP_NUMBER (or TWILIO_MESSAGING_SERVICE_SID)")
            if missing:
                report.append(f"{label}: missing {', '.join(missing)}")
        if not (self.TWILIO_OTP_CONTENT_SID or "").strip():
            report.append(
                "Signup codes outside WhatsApp's 24-hour window: missing TWILIO_OTP_CONTENT_SID"
            )
        return report


def load_settings() -> Settings:
    """Load settings, turning failures into a readable error that names variables only."""
    try:
        return Settings()
    except ValidationError as exc:
        problems = []
        for error in exc.errors(include_input=False, include_url=False, include_context=False):
            name = ".".join(str(part) for part in error["loc"])
            message = error["msg"].removeprefix("Value error, ")
            if error["type"] == "missing":
                message = "is required but is not set"
            problems.append(f"  - {name} {message}" if name else f"  - {message}")
    except SettingsError as exc:
        # Raised for malformed JSON; the message names the field, not its value.
        problems = [f"  - {exc} (lists must be valid JSON)"]
    hint = "Edit" if ENV_FILE.exists() else "Copy backend/.env.example to"
    raise ConfigurationError(
        "Invalid backend configuration:\n"
        + "\n".join(problems)
        + f"\n{hint} {ENV_FILE} and fill in the variables above."
    )


settings = load_settings()

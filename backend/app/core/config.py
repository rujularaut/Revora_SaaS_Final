import ipaddress
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from email_validator import EmailNotValidError, validate_email
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError
from pydantic import ValidationError, field_validator, model_validator

# Always backend/.env, regardless of the directory the process is started from.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"

# Values that have been committed to this repository are public, so they are never
# acceptable as real secrets. The first is the prefix used by .env.example.
PLACEHOLDER_PREFIX = "replace-with-"
PUBLIC_SECRET_KEY_PREFIX = "revora_super_secret_jwt_key_development_only"
PUBLIC_ADMIN_PASSWORD = "RevoraAdmin123!"


#: Names that are reserved for examples and private networks, so no visitor can open them.
UNREACHABLE_DOMAINS = {"example", "invalid", "test", "local", "localhost", "internal"}


def is_public_https(value: Optional[str]) -> bool:
    """An https address that a visitor could really open. Does not look at what is there."""
    try:
        url = urlsplit((value or "").strip())
        host = (url.hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    labels = host.split(".")
    return (
        url.scheme == "https"
        and url.username is None
        and len(labels) > 1
        and all(labels)
        and labels[-1] not in UNREACHABLE_DOMAINS
        and labels[-2] != "example"
    )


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

    # Development portal account. Without both of these no administrator is created.
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: Optional[str] = None

    # Frontend URL for password reset links & email redirection
    FRONTEND_URL: str = "http://localhost:5173"

    # SMTP Email Settings (Optional - leave empty for development console mode)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    # No default: an address nobody configured is an address nobody checked.
    EMAILS_FROM_EMAIL: Optional[str] = None
    # Set by a person, once the mail provider has verified that address. A program cannot tell.
    EMAILS_FROM_VERIFIED: bool = False
    EMAILS_FROM_NAME: str = "TickReply AI"

    # TEMPORARY, local development only: see app/core/dev_otp_bypass.py.
    DEV_OTP_BYPASS: bool = False

    # Google Business Profile connection (server-side only).
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    # Fernet key(s), comma separated: the first encrypts, all of them can decrypt. To change
    # the key see app/rotate_google_key.py.
    GOOGLE_TOKEN_ENCRYPTION_KEY: Optional[str] = None
    # Must match the Google Cloud Console exactly. Defaults to FRONTEND_URL plus "/".
    GOOGLE_REDIRECT_URI: Optional[str] = None
    # True while the OAuth consent screen is in "Testing": refresh tokens last 7 days.
    GOOGLE_OAUTH_TESTING_MODE: bool = True
    # Totals, ratings and trends calculated from Google reviews: see app/core/review_metrics.py.
    # Keep this false until Google has confirmed in writing that they are allowed.
    GOOGLE_REVIEW_AGGREGATION_ALLOWED: bool = False
    # Global Google-review AI. The approved local pilot uses a separate exact allowlist.
    GOOGLE_REVIEW_AI_ALLOWED: bool = False
    GOOGLE_REVIEW_AI_PILOT_ENABLED: bool = False
    # Global copying remains off and is refused in production; the separate pilot is allowlisted.
    GOOGLE_REVIEW_SYNC_ENABLED: bool = False
    # A narrowly allowlisted test pilot. This is separate from the global gate and is only
    # available in an explicitly configured development or test environment.
    GOOGLE_REVIEW_SYNC_PILOT_ENABLED: bool = False
    GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID: Optional[int] = None
    GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID: Optional[int] = None
    # Zero disables polling. Enabled polling has a conservative minimum interval.
    GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS: int = 0

    # The published legal documents. Signup is closed outside development until both are set.
    TERMS_URL: Optional[str] = None
    PRIVACY_URL: Optional[str] = None

    # Plug-and-Play API Keys (Optional - dynamic fallbacks applied if omitted)
    OPENAI_API_KEY: Optional[str] = None
    # GEMINI_API_KEY is server-side only: it is never returned by any API response.
    GEMINI_API_KEY: Optional[str] = None
    # Gemini AI (Phase 1). The default is a specific stable model id (not the
    # auto-updating `gemini-flash-latest` alias) so behaviour cannot shift silently.
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: int = 20
    GEMINI_TEMPERATURE: float = 0.7
    # Every WhatsApp message except verification codes: review alerts, test messages and the answers
    # to YES / EDIT / SKIP. While it is off nothing is queued either, so nothing is sent later.
    WHATSAPP_NOTIFICATIONS_ENABLED: bool = False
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
    # Validate the X-Twilio-Signature on the inbound webhook. False is refused unless
    # ENVIRONMENT is explicitly development or test, to drive the webhook from a local script.
    TWILIO_WEBHOOK_VALIDATE: bool = True
    # The exact address configured at Twilio, which is what Twilio signs. Needed behind a proxy
    # that ends TLS, because the backend then sees another address.
    TWILIO_WEBHOOK_URL: Optional[str] = None
    # Public address of <API>/api/v1/webhooks/twilio/whatsapp/status, where Twilio reports whether
    # a message was delivered. Without it that is never known, and never claimed.
    TWILIO_STATUS_CALLBACK_URL: Optional[str] = None
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None

    # Razorpay payments, in INR only. The webhook secret is set in the Razorpay Dashboard for the
    # address <API>/api/v1/billing/webhook; a payment is confirmed there if the browser is closed.
    # These credentials are server-side only: never expose KEY_SECRET / WEBHOOK_SECRET to the client.
    RAZORPAY_KEY_ID: Optional[str] = None
    RAZORPAY_KEY_SECRET: Optional[str] = None
    RAZORPAY_WEBHOOK_SECRET: Optional[str] = None
    # Prices and limits are provisional until the owner confirms them. Until then customers are
    # told so, and nothing can be bought with live keys. Test mode works.
    PRICES_CONFIRMED: bool = False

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

    @field_validator("ENVIRONMENT")
    @classmethod
    def require_known_environment(cls, value: str) -> str:
        # "prod" or "live" would otherwise silently switch every production check off.
        value = value.strip().lower()
        if value not in ("development", "test", "production"):
            raise ValueError("must be development, test or production")
        return value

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

    @field_validator("ALGORITHM")
    @classmethod
    def require_signing_algorithm(cls, value: str) -> str:
        # "none" would accept unsigned sessions; the others need a different kind of key.
        if value not in ("HS256", "HS384", "HS512"):
            raise ValueError("must be HS256, HS384 or HS512")
        return value

    @field_validator("EMAILS_FROM_EMAIL")
    @classmethod
    def require_email_address(cls, value: Optional[str]) -> Optional[str]:
        value = (value or "").strip()
        if not value:
            return None
        try:
            return validate_email(value, check_deliverability=False).normalized
        except EmailNotValidError:
            raise ValueError("is not a usable email address") from None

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

    @property
    def is_local(self) -> bool:
        """Explicitly not a public server. Forgetting ENVIRONMENT does not count."""
        return "ENVIRONMENT" in self.model_fields_set and self.ENVIRONMENT.lower() in ("development", "test")

    @property
    def allowed_origins(self) -> List[str]:
        """The websites that may use the API with a visitor's session. The default list only
        contains addresses for development, so a server does not use it."""
        origins = self.CORS_ORIGINS if self.is_local or "CORS_ORIGINS" in self.model_fields_set else []
        url = urlsplit(self.FRONTEND_URL)
        return list(dict.fromkeys([*(o.rstrip("/") for o in origins), f"{url.scheme}://{url.netloc}"]))

    @property
    def email_sender(self) -> Optional[str]:
        """The address our emails come from, or None if none may be used. During development
        that can be your own SMTP account; elsewhere it must be set and verified."""
        if self.is_local:
            return self.EMAILS_FROM_EMAIL or (self.SMTP_USER or "").strip() or None
        return self.EMAILS_FROM_EMAIL if self.EMAILS_FROM_VERIFIED else None

    @property
    def legal_documents(self) -> Optional[dict]:
        """The published Terms and Privacy Policy, or None unless both have a usable address."""
        terms, privacy = (self.TERMS_URL or "").strip(), (self.PRIVACY_URL or "").strip()
        if terms == privacy or not (is_public_https(terms) and is_public_https(privacy)):
            return None
        return {"terms_url": terms, "privacy_url": privacy}

    def google_review_sync_enabled_for(self, business_id: int, location_id: Optional[int] = None) -> bool:
        if self.GOOGLE_REVIEW_SYNC_ENABLED:
            return True
        return (
            self.GOOGLE_REVIEW_SYNC_PILOT_ENABLED
            and self.is_local
            and self.GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID == business_id
            and (
                location_id is None
                or self.GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID == location_id
            )
        )

    def google_review_ai_enabled_for(self, business_id: int, location_id: int) -> bool:
        if self.GOOGLE_REVIEW_AI_ALLOWED:
            return True
        return (
            self.GOOGLE_REVIEW_AI_PILOT_ENABLED
            and not self.GOOGLE_REVIEW_SYNC_ENABLED
            and self.GOOGLE_REVIEW_SYNC_PILOT_ENABLED
            and self.is_local
            and self.GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID == business_id
            and self.GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID == location_id
        )

    @property
    def signup_open(self) -> bool:
        return self.is_local or self.legal_documents is not None

    @model_validator(mode="after")
    def refuse_unsigned_webhooks_on_servers(self):
        if not self.TWILIO_WEBHOOK_VALIDATE and not self.is_local:
            raise ValueError(
                "TWILIO_WEBHOOK_VALIDATE=false is only allowed when ENVIRONMENT is explicitly set to development or test"
            )
        return self

    @model_validator(mode="after")
    def refuse_bypass_outside_development(self):
        if self.DEV_OTP_BYPASS and not self.is_explicit_development:
            raise ValueError("DEV_OTP_BYPASS is only allowed when ENVIRONMENT is explicitly set to development")
        return self

    @model_validator(mode="after")
    def validate_google_review_pilot(self):
        if self.GOOGLE_REVIEW_SYNC_PILOT_ENABLED:
            if self.GOOGLE_REVIEW_SYNC_ENABLED:
                raise ValueError("The Google review pilot must not be combined with the global sync flag")
            if not self.is_local:
                raise ValueError(
                    "GOOGLE_REVIEW_SYNC_PILOT_ENABLED requires ENVIRONMENT to be explicitly set to development or test"
                )
            if (
                not self.GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID
                or self.GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID < 1
                or not self.GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID
                or self.GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID < 1
            ):
                raise ValueError(
                    "The Google review pilot requires GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID and "
                    "GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID"
                )
        if self.GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS:
            if self.GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS < 900:
                raise ValueError("GOOGLE_REVIEW_SYNC_POLL_INTERVAL_SECONDS must be at least 900, or 0 to disable")
            if not self.GOOGLE_REVIEW_SYNC_PILOT_ENABLED:
                raise ValueError("Google review polling requires GOOGLE_REVIEW_SYNC_PILOT_ENABLED")
        return self

    @model_validator(mode="after")
    def validate_google_review_ai_pilot(self):
        if self.GOOGLE_REVIEW_AI_PILOT_ENABLED:
            if self.GOOGLE_REVIEW_AI_ALLOWED:
                raise ValueError("The Google review AI pilot must not be combined with the global AI flag")
            if self.GOOGLE_REVIEW_SYNC_ENABLED or not self.GOOGLE_REVIEW_SYNC_PILOT_ENABLED:
                raise ValueError(
                    "The Google review AI pilot requires the global sync flag off and the scoped sync pilot enabled"
                )
            if not self.is_local:
                raise ValueError(
                    "GOOGLE_REVIEW_AI_PILOT_ENABLED requires ENVIRONMENT to be explicitly set to development or test"
                )
            if (
                not self.GOOGLE_REVIEW_SYNC_PILOT_BUSINESS_ID
                or not self.GOOGLE_REVIEW_SYNC_PILOT_LOCATION_ID
            ):
                raise ValueError(
                    "The Google review AI pilot requires the exact business and location IDs from the scoped sync pilot"
                )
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
            if len(self.SECRET_KEY) < 32:
                raise ValueError("SECRET_KEY must have at least 32 characters in production")
            for name in ("GOOGLE_REDIRECT_URI", "TWILIO_WEBHOOK_URL", "TWILIO_STATUS_CALLBACK_URL"):
                if (getattr(self, name) or "").strip() and not is_public_https(getattr(self, name)):
                    raise ValueError(f"{name} must be a public https:// address in production")
            if "CORS_ORIGINS" in self.model_fields_set and not all(is_public_https(o) for o in self.CORS_ORIGINS):
                raise ValueError("CORS_ORIGINS must only list public https:// addresses in production")
            if self.GOOGLE_REVIEW_SYNC_ENABLED:
                raise ValueError("GOOGLE_REVIEW_SYNC_ENABLED must stay false in production, see app/core/config.py")
            if (self.RAZORPAY_KEY_ID or "").strip() and not (self.RAZORPAY_WEBHOOK_SECRET or "").strip():
                raise ValueError("RAZORPAY_WEBHOOK_SECRET must be set before production takes payments")
            if (self.SMTP_USER or "").strip() and (self.SMTP_PASSWORD or "").strip() and not self.email_sender:
                raise ValueError(
                    "EMAILS_FROM_EMAIL must be set to a sender address that your mail provider has verified, and "
                    "EMAILS_FROM_VERIFIED to true, before production sends email"
                )
        return self

    def unconfigured_integrations(self) -> List[str]:
        """Describe optional integrations that are off, by variable name only."""
        groups = {
            "Google Business Profile": [
                "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_TOKEN_ENCRYPTION_KEY",
            ],
            "Password reset email": ["SMTP_USER", "SMTP_PASSWORD"] + ([] if self.is_local else ["EMAILS_FROM_EMAIL"]),
            "Gemini AI": ["GEMINI_API_KEY"],
            "Twilio WhatsApp (also required for signup codes)": ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN"],
            "Razorpay": ["RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"],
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
        if not self.signup_open:
            report.append("Public signup: TERMS_URL and PRIVACY_URL must be the two published https addresses")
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

"""
Revora SaaS — Application Settings.

Loads configuration from environment variables / .env file.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Database ──────────────────────────────────────────────
    DATABASE_URL: str = (
        "postgresql+asyncpg://revora:revora_dev_pass@localhost:5432/revora_dev"
    )

    # ── Security ──────────────────────────────────────────────
    SECRET_KEY: str = "change-me-to-a-random-secret-in-production"

    # ── App ───────────────────────────────────────────────────
    DEBUG: bool = True
    APP_NAME: str = "Revora SaaS"
    API_V1_PREFIX: str = "/api/v1"


# Singleton instance — import this wherever settings are needed.
settings = Settings()

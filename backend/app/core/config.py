from typing import List, Union
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "Revora SaaS Backend"
    API_V1_STR: str = "/api/v1"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://revora:revorapass@localhost:5433/revora_db"

    # JWT Security
    SECRET_KEY: str = "revora_super_secret_jwt_key_development_only_change_in_production_987654321"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # Development portal account. Set these through environment variables before deployment.
    ADMIN_EMAIL: str = "admin@revora.ai"
    ADMIN_PASSWORD: str = "RevoraAdmin123!"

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

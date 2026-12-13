from __future__ import annotations

from datetime import timedelta
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL = "postgresql+asyncpg://finc:finc@localhost:5432/finc"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENV: Literal["development", "test", "production"] = "development"
    PROJECT_NAME: str = "FinC API"

    DATABASE_URL: str = DEFAULT_DATABASE_URL

    JWT_SECRET_KEY: str = "dev-only-change-me-please-use-32-bytes"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Comma-separated origins. Empty means no browser CORS; mobile clients do not need it.
    CORS_ORIGINS: str = ""

    # Self-host default: /auth/setup creates the first admin, then registration closes.
    ALLOW_REGISTRATION: bool = False

    @model_validator(mode="after")
    def validate_secrets(self) -> Settings:
        if (
            self.ENV == "production"
            and self.JWT_SECRET_KEY == "dev-only-change-me-please-use-32-bytes"
        ):
            raise ValueError("JWT_SECRET_KEY must be set in production")
        if len(self.JWT_SECRET_KEY) < 32 and self.ENV != "test":
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters")
        if not self.DATABASE_URL.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg driver")
        if self.ENV == "production" and self.DATABASE_URL == DEFAULT_DATABASE_URL:
            raise ValueError("DATABASE_URL must be set in production")
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list explicit origins, not '*'")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def access_token_expire(self) -> timedelta:
        return timedelta(minutes=self.ACCESS_TOKEN_EXPIRE_MINUTES)

    @property
    def refresh_token_expire(self) -> timedelta:
        return timedelta(days=self.REFRESH_TOKEN_EXPIRE_DAYS)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

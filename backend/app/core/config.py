"""Application configuration loaded from environment variables / .env."""
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "FindMyThings AI Backend"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    CORS_ORIGINS: str = "http://localhost:8081,http://localhost:19006,http://localhost:3000"

    # Database (PostgreSQL in production; SQLite fallback for zero-config local dev/tests)
    DATABASE_URL: str = "sqlite:///./findmythings_dev.db"
    DB_ECHO: bool = False

    # Authentication (Supabase Auth + Local JWT)
    AUTH_MODE: Literal["auto", "supabase", "local"] = "auto"
    JWT_SECRET_KEY: str = Field(
        default="dev-only-insecure-secret-change-in-production-32bytes",
        min_length=16,
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Supabase project settings
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = "findmythings-images"
    SUPABASE_STORAGE_PUBLIC: bool = True

    # Storage settings
    STORAGE_MODE: Literal["auto", "supabase", "local"] = "auto"
    LOCAL_STORAGE_DIR: str = "./uploads"
    PUBLIC_BASE_URL: str = "http://localhost:8000"
    MAX_UPLOAD_SIZE_MB: int = 15

    # Temporal location freshness thresholds
    FRESHNESS_RECENT_DAYS: int = 7
    FRESHNESS_NEEDS_VERIFICATION_DAYS: int = 30

    @property
    def cors_origin_list(self) -> list[str]:
        raw = self.CORS_ORIGINS.strip()
        if raw == "*":
            return ["*"]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def supabase_auth_configured(self) -> bool:
        return bool(self.SUPABASE_URL.strip() and self.SUPABASE_ANON_KEY.strip())

    @property
    def supabase_storage_configured(self) -> bool:
        key = self.SUPABASE_SERVICE_ROLE_KEY.strip() or self.SUPABASE_ANON_KEY.strip()
        return bool(self.SUPABASE_URL.strip() and key and self.SUPABASE_STORAGE_BUCKET.strip())

    @property
    def resolved_auth_mode(self) -> Literal["supabase", "local"]:
        if self.AUTH_MODE == "supabase":
            return "supabase"
        if self.AUTH_MODE == "local":
            return "local"
        return "supabase" if self.supabase_auth_configured else "local"

    @property
    def resolved_storage_mode(self) -> Literal["supabase", "local"]:
        if self.STORAGE_MODE == "supabase":
            return "supabase"
        if self.STORAGE_MODE == "local":
            return "local"
        return "supabase" if self.supabase_storage_configured else "local"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

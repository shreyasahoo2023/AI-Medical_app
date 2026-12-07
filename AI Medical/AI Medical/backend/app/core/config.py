"""Application configuration loaded cleanly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime settings for the AI Medical backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI Medical Assistant API"
    app_version: str = "1.0.0"
    environment: Literal["development", "staging", "production"] = "development"

    frontend_url: str = "http://localhost:5173"
    cors_extra_origins: str = "http://127.0.0.1:5173,https://doc-re.netlify.app"

    # Provider-independent Vision AI configuration
    vision_provider: Literal["gemini"] = "gemini"
    gemini_api_key: str = ""
    gemini_api_keys: str = ""
    vision_model: str = ""

    # Optional private-network multilingual TTS worker for medical drawings.
    indic_tts_service_url: str = ""
    indic_tts_service_token: str = ""
    indic_tts_timeout_seconds: int = 180

    # File upload & preprocessing limits
    max_file_size_mb: int = 10
    max_pdf_pages: int = 10
    max_image_dimension: int = 8000
    vision_timeout_seconds: int = 60
    rate_limit_per_minute: int = 30

    # Safety & Auth controls
    synthetic_demo_mode: bool = True
    allow_demo_guest: bool = True
    enable_public_drug_lookup: bool = True

    # Optional Supabase / Postgres / Redis integration
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "medical-documents"
    database_url: str = ""
    redis_url: str = ""

    # Optional Web Push delivery. Private and encryption keys remain backend-only.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@example.com"
    push_subscription_encryption_key: str = ""

    @property
    def max_file_size_bytes(self) -> int:
        """Maximum allowed upload payload in bytes."""
        return self.max_file_size_mb * 1024 * 1024

    @property
    def gemini_key_pool(self) -> list[str]:
        """Ordered deduplicated list of primary + optional backup Gemini API keys."""
        raw = [self.gemini_api_key, *self.gemini_api_keys.split(",")]
        return list(dict.fromkeys(k.strip() for k in raw if k.strip()))

    @property
    def allowed_origins(self) -> list[str]:
        """Deduplicated CORS origins list normalized without trailing slashes."""
        raw = [self.frontend_url, *self.cors_extra_origins.split(",")]
        return list(
            dict.fromkeys(
                origin.strip().rstrip("/") for origin in raw if origin.strip().rstrip("/")
            )
        )


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()

"""Application configuration loaded cleanly from environment variables."""

from functools import lru_cache
from pathlib import Path
import secrets
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
REPO_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    """Strongly-typed backend settings with secure defaults for local dev."""

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "ClipForge AI"
    APP_VERSION: str = "0.2.0"
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    # Security
    SECRET_KEY: str = "dev-only-change-before-production-secret-key"
    ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    PASSWORD_RESET_EXPIRE_MINUTES: int = 30
    SIGNED_URL_TTL_SECONDS: int = 300
    RATE_LIMIT_PER_MINUTE: int = 120

    # Database
    DATABASE_URL: str = f"sqlite:///{(REPO_ROOT / 'storage' / 'clipforge.db').as_posix()}"

    # Queue / Worker
    REDIS_URL: str = ""
    WORKER_INLINE_FALLBACK: bool = True

    # Storage
    STORAGE_BACKEND: str = "local"
    STORAGE_LOCAL_ROOT: str = str(REPO_ROOT / "storage" / "private")
    S3_ENDPOINT_URL: str = ""
    S3_BUCKET: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_REGION: str = "auto"

    # Media Limits
    UPLOAD_MAX_MB: int = 512
    URL_IMPORT_MAX_MB: int = 512
    MAX_DURATION_SECONDS: int = 3600
    FFMPEG_TIMEOUT_SECONDS: int = 300

    # AI / Transcription
    TRANSCRIPTION_PROVIDER: str = "auto"
    WHISPER_MODEL_SIZE: str = "tiny"
    LLM_PROVIDER: str = "auto"
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""

    # Official Social OAuth Credentials
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    TIKTOK_CLIENT_KEY: str = ""
    TIKTOK_CLIENT_SECRET: str = ""
    LINKEDIN_CLIENT_ID: str = ""
    LINKEDIN_CLIENT_SECRET: str = ""
    X_CLIENT_ID: str = ""
    X_CLIENT_SECRET: str = ""

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, value: str, info) -> str:
        env = (info.data.get("ENVIRONMENT") or "development").lower()
        if env == "production" and (
            not value or value == "dev-only-change-before-production-secret-key" or len(value) < 32
        ):
            raise ValueError("Production requires a strong SECRET_KEY (>= 32 chars).")
        if not value:
            return secrets.token_urlsafe(48)
        return value

    @property
    def storage_root_path(self) -> Path:
        p = Path(self.STORAGE_LOCAL_ROOT)
        if not p.is_absolute():
            p = (REPO_ROOT / p).resolve()
        return p

    @property
    def upload_max_bytes(self) -> int:
        return self.UPLOAD_MAX_MB * 1024 * 1024

    @property
    def url_import_max_bytes(self) -> int:
        return self.URL_IMPORT_MAX_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_root_path.mkdir(parents=True, exist_ok=True)
    (REPO_ROOT / "storage").mkdir(parents=True, exist_ok=True)
    return settings

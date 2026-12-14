"""Application configuration loaded cleanly from environment variables."""

from functools import lru_cache
import json
from pathlib import Path
import secrets
from typing import Any, List, Union
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
REPO_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    """Strongly-typed backend settings with secure defaults for local dev and cloud deployment."""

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
    CORS_ORIGINS: Union[List[str], str] = Field(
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

    # Database (supports PostgreSQL in cloud and SQLite locally)
    DATABASE_URL: str = f"sqlite:///{(REPO_ROOT / 'storage' / 'clipforge.db').as_posix()}"

    # Queue / Worker
    REDIS_URL: str = ""
    WORKER_INLINE_FALLBACK: bool = True
    WORKER_MAX_CONCURRENCY: int = 2

    # Storage ("local" or "s3" for AWS S3 / Cloudflare R2 / Supabase S3 / MinIO)
    STORAGE_BACKEND: str = "local"
    STORAGE_LOCAL_ROOT: str = str(REPO_ROOT / "storage" / "private")
    SIGNED_URL_TTL_CLOUD_SECONDS: int = 1800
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

    # Official Social Login (Google / Facebook user sign-in)
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    FACEBOOK_APP_ID: str = ""
    FACEBOOK_APP_SECRET: str = ""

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

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize managed cloud Postgres URIs (including Supabase SSL) and repo-relative SQLite paths."""
        val = (value or "").strip()
        if val.startswith("postgres://"):
            val = "postgresql+psycopg2://" + val[len("postgres://") :]
        elif val.startswith("postgresql://") and "+psycopg" not in val and "+asyncpg" not in val:
            val = "postgresql+psycopg2://" + val[len("postgresql://") :]
        if val.startswith("sqlite:///./"):
            rel = val[len("sqlite:///./") :]
            return f"sqlite:///{(REPO_ROOT / rel).as_posix()}"
        if ("supabase.co" in val or "supabase.com" in val) and "sslmode=" not in val:
            sep = "&" if urlparse(val).query else "?"
            val = f"{val}{sep}sslmode=require"
        return val

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> List[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(v).strip() for v in parsed if str(v).strip()]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in raw.split(",") if part.strip()]
        return ["http://localhost:3000"]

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
    def effective_cors_origins(self) -> List[str]:
        origins = list(self.CORS_ORIGINS) if isinstance(self.CORS_ORIGINS, list) else []
        fe = (self.FRONTEND_URL or "").strip().rstrip("/")
        if fe and fe not in origins:
            origins.append(fe)
        return origins

    @property
    def is_s3_backend(self) -> bool:
        return self.STORAGE_BACKEND.lower() == "s3"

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

    @property
    def effective_google_client_id(self) -> str:
        return self.GOOGLE_CLIENT_ID.strip() or self.YOUTUBE_CLIENT_ID.strip()

    @property
    def effective_google_client_secret(self) -> str:
        return self.GOOGLE_CLIENT_SECRET.strip() or self.YOUTUBE_CLIENT_SECRET.strip()

    @property
    def effective_facebook_app_id(self) -> str:
        return self.FACEBOOK_APP_ID.strip() or self.META_APP_ID.strip()

    @property
    def effective_facebook_app_secret(self) -> str:
        return self.FACEBOOK_APP_SECRET.strip() or self.META_APP_SECRET.strip()


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_root_path.mkdir(parents=True, exist_ok=True)
    if settings.DATABASE_URL.startswith("sqlite"):
        (REPO_ROOT / "storage").mkdir(parents=True, exist_ok=True)
    return settings

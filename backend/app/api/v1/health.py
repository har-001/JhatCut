"""Health and capability diagnostics endpoints."""

import shutil
from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import check_db_health

router = APIRouter(prefix="/health", tags=["health"])


def _check_redis(redis_url: str) -> bool:
    if not redis_url:
        return False
    try:
        import redis

        client = redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
        return bool(client.ping())
    except Exception:
        return False


@router.get("")
def health_check():
    settings = get_settings()
    db_ok = check_db_health()
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    ffprobe_ok = shutil.which("ffprobe") is not None
    ytdlp_ok = shutil.which("yt-dlp") is not None
    db_backend = "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql"
    s3_configured = bool(
        settings.is_s3_backend
        and settings.S3_BUCKET
        and settings.S3_ACCESS_KEY
        and settings.S3_SECRET_KEY
    )

    return {
        "status": "ok" if db_ok else "degraded",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "database": "connected" if db_ok else "error",
        "database_backend": db_backend,
        "capabilities": {
            "ffmpeg": ffmpeg_ok,
            "ffprobe": ffprobe_ok,
            "yt_dlp": ytdlp_ok,
            "storage_backend": settings.STORAGE_BACKEND,
            "s3_configured": s3_configured,
            "worker_inline_fallback": settings.WORKER_INLINE_FALLBACK,
            "gemini_configured": bool(settings.GEMINI_API_KEY),
            "openai_configured": bool(settings.OPENAI_API_KEY),
            "redis_configured": bool(settings.REDIS_URL),
            "redis_connected": _check_redis(settings.REDIS_URL),
        },
    }

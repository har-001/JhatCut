"""Health and capability diagnostics endpoints."""

import shutil
from fastapi import APIRouter

from app.core.config import get_settings
from app.core.database import check_db_health

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def health_check():
    settings = get_settings()
    db_ok = check_db_health()
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    ffprobe_ok = shutil.which("ffprobe") is not None
    ytdlp_ok = shutil.which("yt-dlp") is not None

    return {
        "status": "ok" if db_ok else "degraded",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "database": "connected" if db_ok else "error",
        "capabilities": {
            "ffmpeg": ffmpeg_ok,
            "ffprobe": ffprobe_ok,
            "yt_dlp": ytdlp_ok,
            "storage_backend": settings.STORAGE_BACKEND,
            "gemini_configured": bool(settings.GEMINI_API_KEY),
            "openai_configured": bool(settings.OPENAI_API_KEY),
            "redis_configured": bool(settings.REDIS_URL),
        },
    }

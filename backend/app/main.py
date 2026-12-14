"""ClipForge AI FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import Base, get_engine
from app.core.logging import configure_logging
from app.workers.runner import start_inline_scheduler, stop_inline_scheduler
import app.models  # noqa: F401


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    logger = configure_logging()
    logger.info("Starting %s backend (env=%s)", settings.APP_NAME, settings.ENVIRONMENT)
    # Ensure schema exists for seamless local startup; Alembic manages versioned migrations.
    Base.metadata.create_all(bind=get_engine())
    start_inline_scheduler()
    yield
    stop_inline_scheduler()
    logger.info("Shutting down %s backend", settings.APP_NAME)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.effective_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()

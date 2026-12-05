"""API v1 router registry."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    auth,
    brand_kits,
    editor,
    health,
    jobs,
    media,
    projects,
    publishing,
    social,
    storage,
    studio,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(projects.router)
api_router.include_router(media.router)
api_router.include_router(studio.router)
api_router.include_router(editor.router)
api_router.include_router(brand_kits.router)
api_router.include_router(social.router)
api_router.include_router(publishing.router)
api_router.include_router(analytics.router)
api_router.include_router(jobs.router)
api_router.include_router(storage.router)

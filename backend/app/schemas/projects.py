"""Project CRUD schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    default_language: str = Field(default="auto", max_length=24)
    target_platforms: List[str] = Field(default_factory=lambda: ["youtube", "instagram"])
    brand_kit_id: Optional[str] = None


class ProjectUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    description: Optional[str] = Field(default=None, max_length=2000)
    status: Optional[str] = Field(default=None, pattern="^(active|archived)$")
    default_language: Optional[str] = Field(default=None, max_length=24)
    target_platforms: Optional[List[str]] = None
    brand_kit_id: Optional[str] = None


class ProjectOut(BaseModel):
    id: str
    workspace_id: str
    owner_id: str
    title: str
    description: Optional[str]
    status: str
    default_language: str
    target_platforms: List[str]
    brand_kit_id: Optional[str]
    created_at: datetime
    updated_at: datetime
    media_count: int = 0
    candidate_count: int = 0
    clip_count: int = 0
    render_count: int = 0
    thumbnail_url: Optional[str] = None
    latest_job_status: Optional[str] = None

    model_config = {"from_attributes": True}

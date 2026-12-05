"""Media ingestion, resumable upload, and URL adapter Pydantic schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class UploadSessionCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=3, max_length=128)
    total_bytes: int = Field(gt=0)
    rights_confirmed: bool


class UploadSessionOut(BaseModel):
    id: str
    project_id: str
    filename: str
    mime_type: str
    total_bytes: int
    uploaded_bytes: int
    chunk_size: int
    status: str

    model_config = {"from_attributes": True}


class UrlImportRequest(BaseModel):
    url: str = Field(min_length=8, max_length=1024)
    rights_confirmed: bool
    title: Optional[str] = Field(default=None, max_length=180)


class MediaProbeOut(BaseModel):
    duration_ms: int
    width: int
    height: int
    fps: float
    video_codec: Optional[str]
    audio_codec: Optional[str]
    has_audio: bool
    rotation: int
    bitrate: int

    model_config = {"from_attributes": True}


class MediaAssetOut(BaseModel):
    id: str
    project_id: str
    source_type: str
    source_url: Optional[str]
    original_filename: str
    mime_type: str
    size_bytes: int
    rights_confirmed: bool
    status: str
    error_message: Optional[str]
    created_at: datetime
    probe: Optional[MediaProbeOut] = None
    preview_url: Optional[str] = None
    thumbnail_url: Optional[str] = None


class IngestResponse(BaseModel):
    media: MediaAssetOut
    job_id: str
    job_status: str

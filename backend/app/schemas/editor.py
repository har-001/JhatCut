"""Pydantic schemas for Clip Editor, EDL versioning, NL assistant, Brand Kits, and Rendering."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RenderAssetOut(BaseModel):
    id: str
    clip_id: str
    format: str
    width: int
    height: int
    duration_ms: int
    size_bytes: int
    checksum_sha256: str
    probe_verified: bool
    stream_url: str
    download_url: str
    thumbnail_url: Optional[str] = None
    created_at: datetime


class RenderJobOut(BaseModel):
    id: str
    clip_id: str
    job_id: Optional[str]
    preset_name: str
    format: str
    resolution: str
    status: str
    progress: int
    stage_message: str
    error_message: Optional[str]
    output_asset: Optional[RenderAssetOut] = None
    created_at: datetime
    updated_at: datetime


class EditVersionOut(BaseModel):
    id: str
    version_number: int
    command_text: Optional[str]
    summary: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ClipCreateRequest(BaseModel):
    media_asset_id: str
    title: str = Field(min_length=1, max_length=180)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    aspect_ratio: str = Field(default="9:16", pattern="^(9:16|1:1|16:9|4:5)$")


class ClipPatchRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    start_ms: Optional[int] = Field(default=None, ge=0)
    end_ms: Optional[int] = Field(default=None, gt=0)
    aspect_ratio: Optional[str] = Field(default=None, pattern="^(9:16|1:1|16:9|4:5)$")
    crop_config: Optional[Dict[str, Any]] = None
    captions_json: Optional[List[Dict[str, Any]]] = None
    caption_style_json: Optional[Dict[str, Any]] = None
    overlays_json: Optional[List[Dict[str, Any]]] = None
    audio_config_json: Optional[Dict[str, Any]] = None
    brand_kit_id: Optional[str] = None
    summary: str = Field(default="Manual timeline edit", max_length=255)


class ClipDetailOut(BaseModel):
    id: str
    project_id: str
    media_asset_id: str
    candidate_id: Optional[str]
    title: str
    start_ms: int
    end_ms: int
    aspect_ratio: str
    crop_config: Dict[str, Any]
    captions_json: List[Dict[str, Any]]
    caption_style_json: Dict[str, Any]
    overlays_json: List[Dict[str, Any]]
    audio_config_json: Dict[str, Any]
    brand_kit_id: Optional[str]
    status: str
    source_preview_url: Optional[str] = None
    source_duration_ms: int = 0
    source_width: int = 0
    source_height: int = 0
    version_count: int = 0
    versions: List[EditVersionOut] = Field(default_factory=list)
    renders: List[RenderJobOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class NLCommandRequest(BaseModel):
    command: str = Field(min_length=1, max_length=500)


class NLCommandResponse(BaseModel):
    applied: bool
    message: str
    operations: List[str]
    clip: ClipDetailOut


class RenderTriggerRequest(BaseModel):
    preset_name: str = Field(default="standard", pattern="^(standard|fast)$")
    format: str = Field(default="mp4", pattern="^(mp4)$")


class BrandKitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    primary_color: str = Field(default="#6366F1", max_length=32)
    accent_color: str = Field(default="#38BDF8", max_length=32)
    font_family: str = Field(default="Inter", max_length=80)
    watermark_text: Optional[str] = Field(default=None, max_length=120)
    watermark_position: str = Field(default="top_right", pattern="^(top_left|top_right|bottom_left|bottom_right)$")
    watermark_opacity: float = Field(default=0.85, ge=0.1, le=1.0)
    caption_preset_json: Dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class BrandKitUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    primary_color: Optional[str] = Field(default=None, max_length=32)
    accent_color: Optional[str] = Field(default=None, max_length=32)
    font_family: Optional[str] = Field(default=None, max_length=80)
    watermark_text: Optional[str] = Field(default=None, max_length=120)
    watermark_position: Optional[str] = Field(default=None, pattern="^(top_left|top_right|bottom_left|bottom_right)$")
    watermark_opacity: Optional[float] = Field(default=None, ge=0.1, le=1.0)
    caption_preset_json: Optional[Dict[str, Any]] = None
    is_default: Optional[bool] = None


class BrandKitOut(BaseModel):
    id: str
    workspace_id: str
    name: str
    primary_color: str
    accent_color: str
    font_family: str
    watermark_text: Optional[str]
    watermark_position: str
    watermark_opacity: float
    caption_preset_json: Dict[str, Any]
    is_default: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

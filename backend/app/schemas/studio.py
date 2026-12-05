"""AI Studio transcription, scene detection, and highlight candidate schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AnalyzeMediaRequest(BaseModel):
    language: str = Field(default="auto", pattern="^(auto|en|hi|hi-en)$")
    target_duration_sec: int = Field(default=30, ge=5, le=180)
    max_clips: int = Field(default=4, ge=1, le=12)
    topic_focus: Optional[str] = Field(default=None, max_length=200)
    tone: str = Field(default="informative", max_length=64)


class TranscriptSegmentOut(BaseModel):
    id: str
    idx: int
    start_ms: int
    end_ms: int
    text: str
    speaker_label: Optional[str]
    confidence: float
    words_json: List[Dict[str, Any]] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class TranscriptOut(BaseModel):
    id: str
    media_asset_id: str
    provider: str
    model_name: str
    language: str
    detected_language: Optional[str]
    confidence_avg: float
    full_text: str
    warnings: List[str]
    segments: List[TranscriptSegmentOut]


class TranscriptSegmentPatch(BaseModel):
    id: str
    text: str = Field(min_length=1, max_length=2000)
    start_ms: Optional[int] = Field(default=None, ge=0)
    end_ms: Optional[int] = Field(default=None, ge=1)


class TranscriptPatchRequest(BaseModel):
    segments: List[TranscriptSegmentPatch] = Field(min_length=1)


class SceneOut(BaseModel):
    id: str
    idx: int
    start_ms: int
    end_ms: int
    score: float
    subject_track_json: Dict[str, Any]

    model_config = {"from_attributes": True}


class ClipCandidateOut(BaseModel):
    id: str
    project_id: str
    media_asset_id: str
    start_ms: int
    end_ms: int
    title: str
    hook_text: str
    transcript_excerpt: str
    language: str
    topic_tags: List[str]
    reason: str
    estimated_score: float
    score_explanation: str
    source_scene_ids: List[str]
    warnings: List[str]
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: str
    job_type: str
    resource_id: str
    status: str
    stage: str
    progress: int
    result_json: Dict[str, Any]
    error_message: Optional[str]
    retry_count: int
    cancel_requested: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

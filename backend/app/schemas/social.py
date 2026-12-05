"""Social OAuth, publishing queue, and analytics schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SocialPlatformInfo(BaseModel):
    platform: str
    display_name: str
    configured: bool
    required_scopes: List[str]
    supports_scheduling: bool
    supports_direct_publish: bool
    missing_env_keys: List[str]
    documentation_notes: str


class SocialConnectionOut(BaseModel):
    id: str
    platform: str
    account_id: str
    account_handle: str
    account_name: str
    scopes: List[str]
    status: str
    token_expires_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class OAuthAuthorizeRequest(BaseModel):
    redirect_uri: Optional[str] = None


class OAuthAuthorizeResponse(BaseModel):
    platform: str
    state: str
    authorization_url: str


class OAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=1)
    state: str = Field(min_length=8)


class MetadataSuggestRequest(BaseModel):
    clip_id: str
    platform: str = Field(pattern="^(youtube|instagram|facebook|tiktok|linkedin|x)$")


class PublishJobCreateRequest(BaseModel):
    render_asset_id: str
    social_connection_id: str
    title: str = Field(min_length=1, max_length=200)
    caption: str = Field(default="", max_length=5000)
    hashtags: List[str] = Field(default_factory=list)
    visibility: str = Field(default="public", pattern="^(public|unlisted|private)$")
    scheduled_for: Optional[datetime] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class PublishJobOut(BaseModel):
    id: str
    render_asset_id: str
    social_connection_id: str
    platform: str
    idempotency_key: str
    title: str
    caption: str
    hashtags: List[str]
    visibility: str
    scheduled_for: Optional[datetime]
    status: str
    attempt_count: int
    last_error: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PublishedPostOut(BaseModel):
    id: str
    publish_job_id: str
    platform: str
    platform_post_id: str
    canonical_url: Optional[str]
    metrics_json: Dict[str, Any]
    metrics_updated_at: Optional[datetime]
    published_at: datetime

    model_config = {"from_attributes": True}

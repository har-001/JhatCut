"""Common internal contract for official social platform OAuth and publishing adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class OAuthTokens:
    access_token: str
    refresh_token: str = ""
    expires_in_sec: Optional[int] = None
    scopes: List[str] = field(default_factory=list)


@dataclass
class SocialIdentity:
    account_id: str
    account_handle: str
    account_name: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PublishOutcome:
    status: str  # "published" | "processing" | "failed" | "unknown"
    platform_post_id: Optional[str] = None
    canonical_url: Optional[str] = None
    raw_response: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None


class PlatformConfigurationError(RuntimeError):
    """Raised when official developer app credentials are not yet configured."""


class SocialPlatformAdapter(ABC):
    platform: str
    display_name: str
    required_scopes: List[str]
    supports_scheduling: bool
    supports_direct_publish: bool
    documentation_notes: str
    missing_env_keys: List[str]

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when required official client credentials are present."""

    @abstractmethod
    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        """Build official OAuth2 authorization URL."""

    @abstractmethod
    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        """Exchange authorization code for OAuth tokens."""

    @abstractmethod
    def get_account_identity(self, access_token: str) -> SocialIdentity:
        """Fetch verified platform account identity using granted OAuth access token."""

    @abstractmethod
    def refresh_access_token(self, refresh_token: str) -> OAuthTokens:
        """Refresh expired OAuth access token where platform supports refresh tokens."""

    @abstractmethod
    def revoke_token(self, access_token: str) -> bool:
        """Revoke OAuth token on platform disconnect where supported."""

    @abstractmethod
    def publish_video(
        self,
        *,
        access_token: str,
        video_path: Path,
        title: str,
        caption: str,
        hashtags: List[str],
        visibility: str,
        scheduled_for: Optional[datetime] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> PublishOutcome:
        """Upload and publish (or schedule) a verified MP4 video via official platform API."""

    @abstractmethod
    def fetch_post_metrics(self, *, access_token: str, platform_post_id: str) -> Dict[str, Any]:
        """Fetch real engagement/view metrics from official platform analytics API."""

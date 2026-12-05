"""Official OAuth2 and Content Publishing adapters for YouTube, Instagram, Facebook, TikTok, LinkedIn, and X."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.services.social.base import (
    OAuthTokens,
    PlatformConfigurationError,
    PublishOutcome,
    SocialIdentity,
    SocialPlatformAdapter,
)


def _format_caption(caption: str, hashtags: List[str]) -> str:
    tags = " ".join(h if h.startswith("#") else f"#{h}" for h in hashtags if h.strip())
    return f"{caption.strip()}\n\n{tags}".strip() if tags else caption.strip()


@contextmanager
def _use_http(injected: Optional[httpx.Client]) -> Iterator[httpx.Client]:
    if injected is not None:
        yield injected
    else:
        with httpx.Client(timeout=30.0) as client:
            yield client


class YouTubeAdapter(SocialPlatformAdapter):
    platform = "youtube"
    display_name = "YouTube Shorts"
    required_scopes = [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube.readonly",
    ]
    supports_scheduling = True
    supports_direct_publish = True
    missing_env_keys = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"]
    documentation_notes = (
        "Uses Google OAuth 2.0 + YouTube Data API v3 resumable upload. "
        "Requires verified Google Cloud OAuth consent screen & YouTube API quota audit for public unverified users."
    )

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def _http(self):
        return _use_http(self._client)

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.YOUTUBE_CLIENT_ID and s.YOUTUBE_CLIENT_SECRET)

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        if not self.is_configured():
            raise PlatformConfigurationError("Configure YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in .env")
        s = get_settings()
        params = urlencode(
            {
                "client_id": s.YOUTUBE_CLIENT_ID,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(self.required_scopes),
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": s.YOUTUBE_CLIENT_ID,
                    "client_secret": s.YOUTUBE_CLIENT_SECRET,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_in_sec=data.get("expires_in"),
            scopes=(data.get("scope") or "").split(),
        )

    def get_account_identity(self, access_token: str) -> SocialIdentity:
        with self._http() as client:
            resp = client.get(
                "https://www.googleapis.com/youtube/v3/channels",
                params={"part": "snippet", "mine": "true"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            data = resp.json()
        items = data.get("items") or []
        if not items:
            raise ValueError("No YouTube channel associated with this Google account")
        ch = items[0]
        snip = ch.get("snippet") or {}
        return SocialIdentity(
            account_id=ch["id"],
            account_handle=snip.get("customUrl") or ch["id"],
            account_name=snip.get("title") or "YouTube Channel",
            metadata={"channel_id": ch["id"]},
        )

    def refresh_access_token(self, refresh_token: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": s.YOUTUBE_CLIENT_ID,
                    "client_secret": s.YOUTUBE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=refresh_token,
            expires_in_sec=data.get("expires_in"),
            scopes=(data.get("scope") or "").split(),
        )

    def revoke_token(self, access_token: str) -> bool:
        try:
            with self._http() as client:
                resp = client.post("https://oauth2.googleapis.com/revoke", params={"token": access_token})
                return resp.status_code in (200, 204)
        except Exception:
            return False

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
        if not video_path.is_file():
            raise FileNotFoundError("Rendered video missing on storage")
        status_block: Dict[str, Any] = {"privacyStatus": visibility if visibility in ("public", "unlisted", "private") else "private"}
        if scheduled_for is not None:
            dt_utc = scheduled_for.astimezone(timezone.utc)
            status_block["privacyStatus"] = "private"
            status_block["publishAt"] = dt_utc.isoformat().replace("+00:00", "Z")

        body = {
            "snippet": {
                "title": (title or "ClipForge Short")[:100],
                "description": _format_caption(caption, hashtags)[:5000],
                "categoryId": "22",
            },
            "status": status_block,
        }
        video_bytes = video_path.read_bytes()
        with self._http() as client:
            init_resp = client.post(
                "https://www.googleapis.com/upload/youtube/v3/videos",
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "X-Upload-Content-Length": str(len(video_bytes)),
                    "X-Upload-Content-Type": "video/mp4",
                },
                json=body,
            )
            init_resp.raise_for_status()
            upload_url = init_resp.headers.get("location")
            if not upload_url:
                raise RuntimeError("YouTube resumable upload missing Location header")
            up_resp = client.put(
                upload_url,
                content=video_bytes,
                headers={"Content-Type": "video/mp4"},
            )
            up_resp.raise_for_status()
            created = up_resp.json()

        vid_id = created.get("id")
        return PublishOutcome(
            status="published",
            platform_post_id=vid_id,
            canonical_url=f"https://youtube.com/shorts/{vid_id}" if vid_id else None,
            raw_response=created,
        )

    def fetch_post_metrics(self, *, access_token: str, platform_post_id: str) -> Dict[str, Any]:
        with self._http() as client:
            resp = client.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "statistics", "id": platform_post_id},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            data = resp.json()
        items = data.get("items") or []
        stats = items[0].get("statistics", {}) if items else {}
        return {
            "views": int(stats.get("viewCount", 0)),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
        }


class _MetaGraphAdapter(SocialPlatformAdapter):
    """Shared Meta Graph API base for Instagram Reels and Facebook Pages."""

    supports_scheduling = False
    supports_direct_publish = True
    missing_env_keys = ["META_APP_ID", "META_APP_SECRET"]

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def _http(self):
        return _use_http(self._client)

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.META_APP_ID and s.META_APP_SECRET)

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        if not self.is_configured():
            raise PlatformConfigurationError("Configure META_APP_ID and META_APP_SECRET in .env")
        s = get_settings()
        params = urlencode(
            {
                "client_id": s.META_APP_ID,
                "redirect_uri": redirect_uri,
                "state": state,
                "scope": ",".join(self.required_scopes),
                "response_type": "code",
            }
        )
        return f"https://www.facebook.com/v21.0/dialog/oauth?{params}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.get(
                "https://graph.facebook.com/v21.0/oauth/access_token",
                params={
                    "client_id": s.META_APP_ID,
                    "client_secret": s.META_APP_SECRET,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            expires_in_sec=data.get("expires_in"),
            scopes=list(self.required_scopes),
        )

    def get_account_identity(self, access_token: str) -> SocialIdentity:
        with self._http() as client:
            resp = client.get(
                "https://graph.facebook.com/v21.0/me/accounts",
                params={"fields": "id,name,instagram_business_account{id,username}", "access_token": access_token},
            )
            resp.raise_for_status()
            data = resp.json()
        pages = data.get("data") or []
        if not pages:
            raise ValueError("No Facebook Page or linked Instagram Professional account found.")
        page = pages[0]
        ig = page.get("instagram_business_account")
        if self.platform == "instagram" and ig:
            return SocialIdentity(
                account_id=ig["id"],
                account_handle=f"@{ig.get('username', ig['id'])}",
                account_name=ig.get("username") or page.get("name", "Instagram Professional"),
                metadata={"page_id": page["id"], "ig_user_id": ig["id"]},
            )
        return SocialIdentity(
            account_id=page["id"],
            account_handle=page.get("name", page["id"]),
            account_name=page.get("name", "Facebook Page"),
            metadata={"page_id": page["id"]},
        )

    def refresh_access_token(self, refresh_token: str) -> OAuthTokens:
        raise PlatformConfigurationError("Meta long-lived tokens are exchanged via fb_exchange_token flow.")

    def revoke_token(self, access_token: str) -> bool:
        try:
            with self._http() as client:
                resp = client.delete(
                    "https://graph.facebook.com/v21.0/me/permissions",
                    params={"access_token": access_token},
                )
                return resp.status_code in (200, 204)
        except Exception:
            return False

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
        meta = metadata or {}
        if self.platform == "instagram":
            ig_id = meta.get("ig_user_id")
            public_video_url = meta.get("public_video_url")
            if not ig_id or not public_video_url:
                return PublishOutcome(
                    status="failed",
                    error_message=(
                        "Instagram Content Publishing API requires an IG Business account ID and a publicly "
                        "fetchable HTTPS video URL (or S3/R2 signed HTTPS URL). Localhost paths cannot be pulled by Meta servers."
                    ),
                )
            with self._http() as client:
                c_resp = client.post(
                    f"https://graph.facebook.com/v21.0/{ig_id}/media",
                    data={
                        "media_type": "REELS",
                        "video_url": public_video_url,
                        "caption": _format_caption(caption, hashtags)[:2200],
                        "access_token": access_token,
                    },
                )
                c_resp.raise_for_status()
                creation_id = c_resp.json()["id"]
                p_resp = client.post(
                    f"https://graph.facebook.com/v21.0/{ig_id}/media_publish",
                    data={"creation_id": creation_id, "access_token": access_token},
                )
                p_resp.raise_for_status()
                media_id = p_resp.json()["id"]
            return PublishOutcome(
                status="published",
                platform_post_id=media_id,
                canonical_url=f"https://www.instagram.com/reel/{media_id}/",
                raw_response=p_resp.json(),
            )

        page_id = meta.get("page_id")
        if not page_id or not video_path.is_file():
            return PublishOutcome(status="failed", error_message="Facebook Page ID or video file missing.")
        with self._http() as client:
            with video_path.open("rb") as fh:
                resp = client.post(
                    f"https://graph-video.facebook.com/v21.0/{page_id}/videos",
                    data={
                        "description": _format_caption(caption, hashtags),
                        "title": title[:100],
                        "access_token": access_token,
                    },
                    files={"source": ("clip.mp4", fh, "video/mp4")},
                )
                resp.raise_for_status()
                data = resp.json()
        return PublishOutcome(
            status="published",
            platform_post_id=data.get("id"),
            canonical_url=f"https://www.facebook.com/{page_id}/videos/{data.get('id')}" if data.get("id") else None,
            raw_response=data,
        )

    def fetch_post_metrics(self, *, access_token: str, platform_post_id: str) -> Dict[str, Any]:
        with self._http() as client:
            resp = client.get(
                f"https://graph.facebook.com/v21.0/{platform_post_id}/insights",
                params={"metric": "plays,likes,comments,shares", "access_token": access_token},
            )
            resp.raise_for_status()
            data = resp.json()
        metrics: Dict[str, Any] = {}
        for item in data.get("data") or []:
            vals = item.get("values") or []
            if vals:
                metrics[item["name"]] = vals[0].get("value", 0)
        return metrics


class InstagramAdapter(_MetaGraphAdapter):
    platform = "instagram"
    display_name = "Instagram Reels"
    required_scopes = ["instagram_basic", "instagram_content_publish", "pages_show_list"]
    documentation_notes = (
        "Requires an Instagram Professional (Business/Creator) account linked to a Facebook Page "
        "and Meta App Review approval for instagram_content_publish."
    )


class FacebookAdapter(_MetaGraphAdapter):
    platform = "facebook"
    display_name = "Facebook Reels & Pages"
    required_scopes = ["pages_manage_posts", "pages_read_engagement", "pages_show_list"]
    documentation_notes = "Publishes to Facebook Pages via Meta Graph Video API after Page permissions approval."


class TikTokAdapter(SocialPlatformAdapter):
    platform = "tiktok"
    display_name = "TikTok"
    required_scopes = ["user.info.basic", "video.upload", "video.publish"]
    supports_scheduling = False
    supports_direct_publish = False
    missing_env_keys = ["TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"]
    documentation_notes = (
        "Uses TikTok Content Posting API v2. Unaudited apps push to creator Inbox drafts; "
        "Direct Post requires TikTok developer audit approval."
    )

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def _http(self):
        return _use_http(self._client)

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.TIKTOK_CLIENT_KEY and s.TIKTOK_CLIENT_SECRET)

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        if not self.is_configured():
            raise PlatformConfigurationError("Configure TIKTOK_CLIENT_KEY and TIKTOK_CLIENT_SECRET in .env")
        s = get_settings()
        params = urlencode(
            {
                "client_key": s.TIKTOK_CLIENT_KEY,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": ",".join(self.required_scopes),
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://www.tiktok.com/v2/auth/authorize/?{params}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://open.tiktokapis.com/v2/oauth/token/",
                data={
                    "client_key": s.TIKTOK_CLIENT_KEY,
                    "client_secret": s.TIKTOK_CLIENT_SECRET,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_in_sec=data.get("expires_in"),
            scopes=(data.get("scope") or "").split(","),
        )

    def get_account_identity(self, access_token: str) -> SocialIdentity:
        with self._http() as client:
            resp = client.get(
                "https://open.tiktokapis.com/v2/user/info/",
                params={"fields": "open_id,display_name,username"},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            user_data = resp.json().get("data", {}).get("user", {})
        oid = user_data.get("open_id", "unknown")
        return SocialIdentity(
            account_id=oid,
            account_handle=f"@{user_data.get('username', oid)}",
            account_name=user_data.get("display_name", "TikTok Creator"),
            metadata={"open_id": oid},
        )

    def refresh_access_token(self, refresh_token: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://open.tiktokapis.com/v2/oauth/token/",
                data={
                    "client_key": s.TIKTOK_CLIENT_KEY,
                    "client_secret": s.TIKTOK_CLIENT_SECRET,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", refresh_token),
            expires_in_sec=data.get("expires_in"),
        )

    def revoke_token(self, access_token: str) -> bool:
        return True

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
        video_bytes = video_path.read_bytes()
        with self._http() as client:
            init_resp = client.post(
                "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "source_info": {
                        "source": "FILE_UPLOAD",
                        "video_size": len(video_bytes),
                        "chunk_size": len(video_bytes),
                        "total_chunk_count": 1,
                    }
                },
            )
            init_resp.raise_for_status()
            d = init_resp.json().get("data", {})
            upload_url = d.get("upload_url")
            publish_id = d.get("publish_id")
            if upload_url:
                put_resp = client.put(
                    upload_url,
                    content=video_bytes,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Range": f"bytes 0-{len(video_bytes)-1}/{len(video_bytes)}",
                    },
                )
                put_resp.raise_for_status()
        return PublishOutcome(
            status="processing",
            platform_post_id=publish_id,
            raw_response=init_resp.json(),
        )

    def fetch_post_metrics(self, *, access_token: str, platform_post_id: str) -> Dict[str, Any]:
        return {}


class LinkedInAdapter(SocialPlatformAdapter):
    platform = "linkedin"
    display_name = "LinkedIn Video"
    required_scopes = ["openid", "profile", "w_member_social"]
    supports_scheduling = False
    supports_direct_publish = True
    missing_env_keys = ["LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"]
    documentation_notes = "Uses LinkedIn OAuth 2.0 + Videos/Posts REST APIs (Share on LinkedIn product required)."

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def _http(self):
        return _use_http(self._client)

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.LINKEDIN_CLIENT_ID and s.LINKEDIN_CLIENT_SECRET)

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        if not self.is_configured():
            raise PlatformConfigurationError("Configure LINKEDIN_CLIENT_ID and LINKEDIN_CLIENT_SECRET in .env")
        s = get_settings()
        params = urlencode(
            {
                "response_type": "code",
                "client_id": s.LINKEDIN_CLIENT_ID,
                "redirect_uri": redirect_uri,
                "state": state,
                "scope": " ".join(self.required_scopes),
            }
        )
        return f"https://www.linkedin.com/oauth/v2/authorization?{params}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://www.linkedin.com/oauth/v2/accessToken",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": s.LINKEDIN_CLIENT_ID,
                    "client_secret": s.LINKEDIN_CLIENT_SECRET,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_in_sec=data.get("expires_in"),
            scopes=list(self.required_scopes),
        )

    def get_account_identity(self, access_token: str) -> SocialIdentity:
        with self._http() as client:
            resp = client.get(
                "https://api.linkedin.com/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            info = resp.json()
        sub = info["sub"]
        return SocialIdentity(
            account_id=sub,
            account_handle=info.get("email") or sub,
            account_name=info.get("name") or "LinkedIn Member",
            metadata={"person_urn": f"urn:li:person:{sub}"},
        )

    def refresh_access_token(self, refresh_token: str) -> OAuthTokens:
        raise PlatformConfigurationError("LinkedIn token refresh requires Enterprise refresh entitlement.")

    def revoke_token(self, access_token: str) -> bool:
        return True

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
        return PublishOutcome(
            status="failed",
            error_message="LinkedIn video binary upload requires Share on LinkedIn + Videos API app approval.",
        )

    def fetch_post_metrics(self, *, access_token: str, platform_post_id: str) -> Dict[str, Any]:
        return {}


class XAdapter(SocialPlatformAdapter):
    platform = "x"
    display_name = "X (Twitter)"
    required_scopes = ["tweet.read", "tweet.write", "users.read", "offline.access"]
    supports_scheduling = False
    supports_direct_publish = True
    missing_env_keys = ["X_CLIENT_ID", "X_CLIENT_SECRET"]
    documentation_notes = "Uses X OAuth 2.0 PKCE. Video media upload requires Basic/Pro paid API entitlement."

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def _http(self):
        return _use_http(self._client)

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.X_CLIENT_ID and s.X_CLIENT_SECRET)

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        if not self.is_configured():
            raise PlatformConfigurationError("Configure X_CLIENT_ID and X_CLIENT_SECRET in .env")
        s = get_settings()
        params = urlencode(
            {
                "response_type": "code",
                "client_id": s.X_CLIENT_ID,
                "redirect_uri": redirect_uri,
                "scope": " ".join(self.required_scopes),
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://twitter.com/i/oauth2/authorize?{params}"

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://api.x.com/2/oauth2/token",
                auth=(s.X_CLIENT_ID, s.X_CLIENT_SECRET),
                data={
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                    "code_verifier": code_verifier,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", ""),
            expires_in_sec=data.get("expires_in"),
            scopes=(data.get("scope") or "").split(),
        )

    def get_account_identity(self, access_token: str) -> SocialIdentity:
        with self._http() as client:
            resp = client.get(
                "https://api.x.com/2/users/me",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            resp.raise_for_status()
            d = resp.json()["data"]
        return SocialIdentity(
            account_id=d["id"],
            account_handle=f"@{d['username']}",
            account_name=d["name"],
        )

    def refresh_access_token(self, refresh_token: str) -> OAuthTokens:
        s = get_settings()
        with self._http() as client:
            resp = client.post(
                "https://api.x.com/2/oauth2/token",
                auth=(s.X_CLIENT_ID, s.X_CLIENT_SECRET),
                data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            )
            resp.raise_for_status()
            data = resp.json()
        return OAuthTokens(
            access_token=data["access_token"],
            refresh_token=data.get("refresh_token", refresh_token),
            expires_in_sec=data.get("expires_in"),
        )

    def revoke_token(self, access_token: str) -> bool:
        return True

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
        return PublishOutcome(
            status="failed",
            error_message="X v2 video upload requires paid Basic/Pro API media upload entitlement.",
        )

    def fetch_post_metrics(self, *, access_token: str, platform_post_id: str) -> Dict[str, Any]:
        return {}


ADAPTER_CLASSES = {
    "youtube": YouTubeAdapter,
    "instagram": InstagramAdapter,
    "facebook": FacebookAdapter,
    "tiktok": TikTokAdapter,
    "linkedin": LinkedInAdapter,
    "x": XAdapter,
}


def get_social_adapter(platform: str, http_client: Optional[httpx.Client] = None) -> SocialPlatformAdapter:
    cls = ADAPTER_CLASSES.get(platform.lower())
    if not cls:
        raise ValueError(f"Unsupported social platform: {platform}")
    return cls(http_client=http_client)

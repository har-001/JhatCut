"""Official OAuth 2.0 user sign-in adapters for Google and Facebook."""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, List, Optional
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings


class AuthOAuthConfigurationError(RuntimeError):
    """Raised when Google or Facebook OAuth client credentials are not configured."""


@dataclass
class OAuthUserProfile:
    provider: str
    provider_user_id: str
    email: str
    email_verified: bool
    full_name: str
    avatar_url: Optional[str] = None


@contextmanager
def _use_http(injected: Optional[httpx.Client]) -> Iterator[httpx.Client]:
    if injected is not None:
        yield injected
    else:
        with httpx.Client(timeout=20.0) as client:
            yield client


class GoogleAuthOAuthProvider:
    """Google OpenID Connect + PKCE S256 login adapter."""

    provider = "google"
    display_name = "Google"
    required_env_keys: List[str] = ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]
    setup_url = "https://console.cloud.google.com/apis/credentials"
    documentation_notes = (
        "Create an OAuth 2.0 Web Application client in Google Cloud Console and authorize "
        "the /auth/callback?provider=google redirect URI. You may also reuse YOUTUBE_CLIENT_ID/SECRET."
    )

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.effective_google_client_id and s.effective_google_client_secret)

    def missing_env_keys(self) -> List[str]:
        s = get_settings()
        missing: List[str] = []
        if not s.effective_google_client_id:
            missing.append("GOOGLE_CLIENT_ID")
        if not s.effective_google_client_secret:
            missing.append("GOOGLE_CLIENT_SECRET")
        return missing

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        s = get_settings()
        if not self.is_configured():
            raise AuthOAuthConfigurationError(
                "Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env to enable Google Sign-In"
            )
        params = urlencode(
            {
                "client_id": s.effective_google_client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "access_type": "offline",
                "prompt": "select_account",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"

    def exchange_and_fetch_profile(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
    ) -> OAuthUserProfile:
        s = get_settings()
        if not self.is_configured():
            raise AuthOAuthConfigurationError("Google Sign-In is not configured")
        with _use_http(self._client) as client:
            token_resp = client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": s.effective_google_client_id,
                    "client_secret": s.effective_google_client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            if not access_token:
                raise ValueError("Google token response omitted access_token")

            info_resp = client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            info_resp.raise_for_status()
            profile = info_resp.json()

        sub = str(profile.get("sub") or "").strip()
        email = str(profile.get("email") or "").strip().lower()
        if not sub or not email:
            raise ValueError("Google userinfo did not provide both user ID and email")

        return OAuthUserProfile(
            provider=self.provider,
            provider_user_id=sub,
            email=email,
            email_verified=bool(profile.get("email_verified", False)),
            full_name=str(profile.get("name") or email.split("@")[0]).strip()[:120],
            avatar_url=profile.get("picture"),
        )


class FacebookAuthOAuthProvider:
    """Official Meta Facebook Login OAuth 2.0 adapter."""

    provider = "facebook"
    display_name = "Facebook"
    required_env_keys: List[str] = ["FACEBOOK_APP_ID", "FACEBOOK_APP_SECRET"]
    setup_url = "https://developers.facebook.com/apps/"
    documentation_notes = (
        "Add the Facebook Login product in Meta for Developers and list "
        "the /auth/callback?provider=facebook URL under Valid OAuth Redirect URIs. "
        "You may also reuse META_APP_ID/META_APP_SECRET."
    )

    def __init__(self, http_client: Optional[httpx.Client] = None) -> None:
        self._client = http_client

    def is_configured(self) -> bool:
        s = get_settings()
        return bool(s.effective_facebook_app_id and s.effective_facebook_app_secret)

    def missing_env_keys(self) -> List[str]:
        s = get_settings()
        missing: List[str] = []
        if not s.effective_facebook_app_id:
            missing.append("FACEBOOK_APP_ID")
        if not s.effective_facebook_app_secret:
            missing.append("FACEBOOK_APP_SECRET")
        return missing

    def create_auth_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        s = get_settings()
        if not self.is_configured():
            raise AuthOAuthConfigurationError(
                "Configure FACEBOOK_APP_ID and FACEBOOK_APP_SECRET in .env to enable Facebook Login"
            )
        params = urlencode(
            {
                "client_id": s.effective_facebook_app_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "email,public_profile",
                "state": state,
            }
        )
        return f"https://www.facebook.com/v20.0/dialog/oauth?{params}"

    def exchange_and_fetch_profile(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
    ) -> OAuthUserProfile:
        s = get_settings()
        if not self.is_configured():
            raise AuthOAuthConfigurationError("Facebook Login is not configured")
        with _use_http(self._client) as client:
            token_resp = client.get(
                "https://graph.facebook.com/v20.0/oauth/access_token",
                params={
                    "client_id": s.effective_facebook_app_id,
                    "client_secret": s.effective_facebook_app_secret,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )
            token_resp.raise_for_status()
            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            if not access_token:
                raise ValueError("Facebook token response omitted access_token")

            me_resp = client.get(
                "https://graph.facebook.com/v20.0/me",
                params={
                    "fields": "id,name,email,picture.type(large)",
                    "access_token": access_token,
                },
            )
            me_resp.raise_for_status()
            profile = me_resp.json()

        fb_id = str(profile.get("id") or "").strip()
        email = str(profile.get("email") or "").strip().lower()
        if not fb_id:
            raise ValueError("Facebook profile response omitted user id")
        if not email:
            raise ValueError(
                "Facebook did not return an email address. Grant email permission or register with email."
            )

        picture_data = (profile.get("picture") or {}).get("data") or {}
        return OAuthUserProfile(
            provider=self.provider,
            provider_user_id=fb_id,
            email=email,
            email_verified=True,
            full_name=str(profile.get("name") or email.split("@")[0]).strip()[:120],
            avatar_url=picture_data.get("url"),
        )


AUTH_OAUTH_PROVIDERS = {
    "google": GoogleAuthOAuthProvider,
    "facebook": FacebookAuthOAuthProvider,
}


def get_auth_oauth_provider(
    provider: str,
    http_client: Optional[httpx.Client] = None,
):
    """Instantiate a user authentication OAuth provider adapter by name."""
    cls = AUTH_OAUTH_PROVIDERS.get((provider or "").strip().lower())
    if cls is None:
        raise ValueError(f"Unsupported sign-in provider: {provider}")
    return cls(http_client=http_client)

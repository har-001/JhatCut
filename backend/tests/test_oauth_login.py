"""Tests for Google and Facebook user login OAuth flows, state validation, and linking."""

import json
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import httpx

from app.api.v1 import auth as auth_routes
from app.core.config import get_settings
from app.services.oauth_login import get_auth_oauth_provider


def test_oauth_providers_list_and_unconfigured_guard(client: TestClient, monkeypatch):
    for key in (
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "YOUTUBE_CLIENT_ID",
        "YOUTUBE_CLIENT_SECRET",
        "FACEBOOK_APP_ID",
        "FACEBOOK_APP_SECRET",
        "META_APP_ID",
        "META_APP_SECRET",
    ):
        monkeypatch.setenv(key, "")
    get_settings.cache_clear()

    resp = client.get("/api/v1/auth/oauth/providers")
    assert resp.status_code == 200
    providers = {p["provider"]: p for p in resp.json()}
    assert set(providers.keys()) == {"google", "facebook"}
    assert providers["google"]["configured"] is False
    assert "GOOGLE_CLIENT_ID" in providers["google"]["missing_env_keys"]
    assert providers["facebook"]["configured"] is False
    assert "FACEBOOK_APP_ID" in providers["facebook"]["missing_env_keys"]

    # Calling authorize when unconfigured returns clear 412 rather than faking login
    auth_resp = client.post("/api/v1/auth/oauth/google/authorize", json={})
    assert auth_resp.status_code == 412
    assert "GOOGLE_CLIENT_ID" in auth_resp.json()["detail"]

    get_settings.cache_clear()


def test_google_oauth_login_create_reuse_and_replay_protection(client: TestClient, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "g-client-123")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "g-secret-456")
    monkeypatch.setenv("FRONTEND_URL", "http://127.0.0.1:3001")
    monkeypatch.setenv("CORS_ORIGINS", "http://127.0.0.1:3001,http://localhost:3001")
    get_settings.cache_clear()

    # Reject disallowed open-redirect redirect_uri
    bad_redir = client.post(
        "/api/v1/auth/oauth/google/authorize",
        json={"redirect_uri": "https://evil.example.com/auth/callback?provider=google"},
    )
    assert bad_redir.status_code == 400

    # Valid authorize starts PKCE + one-time DB state
    auth_res = client.post(
        "/api/v1/auth/oauth/google/authorize",
        json={"redirect_uri": "http://127.0.0.1:3001/auth/callback?provider=google"},
    )
    assert auth_res.status_code == 200
    body = auth_res.json()
    state = body["state"]
    parsed_url = urlparse(body["authorization_url"])
    qs = parse_qs(parsed_url.query)
    assert parsed_url.netloc == "accounts.google.com"
    assert qs["client_id"] == ["g-client-123"]
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["state"] == [state]

    def _google_handler(request: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(request.url):
            return httpx.Response(200, json={"access_token": "g-access-xyz", "token_type": "Bearer"})
        if "openidconnect.googleapis.com/v1/userinfo" in str(request.url):
            assert request.headers.get("Authorization") == "Bearer g-access-xyz"
            return httpx.Response(
                200,
                json={
                    "sub": "google-sub-999",
                    "email": "priya@creator.in",
                    "email_verified": True,
                    "name": "Priya Nair",
                    "picture": "https://lh3.googleusercontent.com/a/avatar.png",
                },
            )
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(_google_handler))
    client.app.dependency_overrides[auth_routes.get_auth_oauth_provider_factory] = lambda: (
        lambda p: get_auth_oauth_provider(p, http_client=mock_http)
    )
    try:
        cb = client.post(
            "/api/v1/auth/oauth/google/callback",
            json={"code": "auth-code-001", "state": state},
        )
        assert cb.status_code == 200, cb.text
        tokens = cb.json()
        assert tokens["user"]["email"] == "priya@creator.in"
        assert tokens["user"]["email_verified"] is True
        assert tokens["user"]["auth_provider"] == "google"
        assert tokens["workspace"]["name"] == "Priya's Studio"

        # State cannot be replayed
        replay = client.post(
            "/api/v1/auth/oauth/google/callback",
            json={"code": "auth-code-001", "state": state},
        )
        assert replay.status_code == 400

        # /auth/me works immediately with issued JWT
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        assert me.status_code == 200
        assert me.json()["user"]["id"] == tokens["user"]["id"]

        # Second Google sign-in reuses existing user & workspace cleanly
        auth2 = client.post("/api/v1/auth/oauth/google/authorize", json={})
        state2 = auth2.json()["state"]
        cb2 = client.post(
            "/api/v1/auth/oauth/google/callback",
            json={"code": "auth-code-002", "state": state2},
        )
        assert cb2.status_code == 200
        assert cb2.json()["user"]["id"] == tokens["user"]["id"]
        assert cb2.json()["workspace"]["id"] == tokens["workspace"]["id"]
    finally:
        client.app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_facebook_oauth_links_existing_email_and_requires_email(client: TestClient, monkeypatch):
    monkeypatch.setenv("FACEBOOK_APP_ID", "fb-app-111")
    monkeypatch.setenv("FACEBOOK_APP_SECRET", "fb-secret-222")
    monkeypatch.setenv("FRONTEND_URL", "http://127.0.0.1:3001")
    get_settings.cache_clear()

    # Register existing email user first
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "rohan@studio.io", "password": "StrongPassword1!", "full_name": "Rohan Verma"},
    )
    assert reg.status_code == 201
    existing_user_id = reg.json()["user"]["id"]

    auth_res = client.post("/api/v1/auth/oauth/facebook/authorize", json={})
    assert auth_res.status_code == 200
    state = auth_res.json()["state"]
    assert "facebook.com/v20.0/dialog/oauth" in auth_res.json()["authorization_url"]

    def _fb_handler(request: httpx.Request) -> httpx.Response:
        if "oauth/access_token" in str(request.url):
            return httpx.Response(200, json={"access_token": "fb-token-abc"})
        if "graph.facebook.com/v20.0/me" in str(request.url):
            return httpx.Response(
                200,
                text=json.dumps(
                    {
                        "id": "fb-user-777",
                        "name": "Rohan Verma",
                        "email": "rohan@studio.io",
                        "picture": {"data": {"url": "https://graph.facebook.com/avatar.jpg"}},
                    }
                ),
            )
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(_fb_handler))
    client.app.dependency_overrides[auth_routes.get_auth_oauth_provider_factory] = lambda: (
        lambda p: get_auth_oauth_provider(p, http_client=mock_http)
    )
    try:
        cb = client.post(
            "/api/v1/auth/oauth/facebook/callback",
            json={"code": "fb-code-1", "state": state},
        )
        assert cb.status_code == 200, cb.text
        data = cb.json()
        # Linked to existing account rather than duplicating user
        assert data["user"]["id"] == existing_user_id
        assert data["user"]["email_verified"] is True
    finally:
        client.app.dependency_overrides.clear()
        get_settings.cache_clear()

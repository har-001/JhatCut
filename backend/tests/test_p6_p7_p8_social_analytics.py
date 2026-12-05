"""Phase P6, P7, P8 tests: encrypted social OAuth, idempotent publishing, retry, usage quotas, and analytics."""

from pathlib import Path
import subprocess

from fastapi.testclient import TestClient
import httpx

from app.api.v1 import publishing as publishing_api
from app.api.v1 import social as social_api
from app.core.database import get_session_factory
from app.core.security import decrypt_secret
from app.models.entities import SocialConnection
from app.services.social.adapters import YouTubeAdapter


def _make_sample_video(dest: Path) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=640x360:rate=24:duration=3",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=3",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "ultrafast",
        "-c:a",
        "aac",
        "-shortest",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest


def test_social_unconfigured_fails_honestly(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "social_unconf@clipforge.dev", "password": "StrongPass123!", "full_name": "Social Tester"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    plats = client.get("/api/v1/social/platforms", headers=headers)
    assert plats.status_code == 200
    assert any(p["platform"] == "youtube" and p["configured"] is False for p in plats.json())

    auth = client.post("/api/v1/social/oauth/youtube/authorize", json={}, headers=headers)
    assert auth.status_code == 412


def test_oauth_encryption_idempotent_publish_and_analytics(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "test-yt-client-id")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "test-yt-client-secret")
    from app.core.config import get_settings

    get_settings.cache_clear()

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(
                200,
                json={
                    "access_token": "ya29.mock-access-token",
                    "refresh_token": "1//mock-refresh-token",
                    "expires_in": 3600,
                    "scope": "https://www.googleapis.com/auth/youtube.upload",
                },
            )
        if "youtube/v3/channels" in url:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "UC_MOCK_123",
                            "snippet": {"title": "ClipForge Sandbox Channel", "customUrl": "@clipforgesandbox"},
                        }
                    ]
                },
            )
        if "upload/youtube/v3/videos" in url and request.method == "POST":
            return httpx.Response(
                200,
                headers={"location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=mock1"},
            )
        if "upload_id=mock1" in url and request.method == "PUT":
            return httpx.Response(200, json={"id": "yt_short_999"})
        if "youtube/v3/videos" in url and request.method == "GET":
            return httpx.Response(
                200,
                json={"items": [{"statistics": {"viewCount": "1420", "likeCount": "98", "commentCount": "12"}}]},
            )
        return httpx.Response(404, json={"error": "unexpected"})

    mock_transport = httpx.MockTransport(_mock_handler)
    monkeypatch.setattr(
        social_api,
        "get_adapter_dependency",
        lambda platform: YouTubeAdapter(http_client=httpx.Client(transport=mock_transport)),
    )
    monkeypatch.setattr(
        publishing_api,
        "_get_adapter",
        lambda platform: YouTubeAdapter(http_client=httpx.Client(transport=mock_transport)),
    )

    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "social_ok@clipforge.dev", "password": "StrongPass123!", "full_name": "Creator YT"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # 1. Start OAuth & verify state
    auth = client.post("/api/v1/social/oauth/youtube/authorize", json={}, headers=headers)
    assert auth.status_code == 200
    state = auth.json()["state"]
    assert "accounts.google.com" in auth.json()["authorization_url"]

    # 2. Callback exchanges code, stores Fernet-encrypted token (NOT plaintext)
    cb = client.post(
        "/api/v1/social/oauth/youtube/callback",
        json={"code": "mock-auth-code", "state": state},
        headers=headers,
    )
    assert cb.status_code == 200, cb.text
    conn_id = cb.json()["id"]
    assert "access_token" not in cb.json()
    assert "encrypted_access_token" not in cb.json()

    # Verify DB encrypted ciphertext decrypts cleanly & differs from plaintext
    with get_session_factory()() as db:
        row = db.query(SocialConnection).filter(SocialConnection.id == conn_id).first()
        assert row is not None
        assert row.encrypted_access_token != "ya29.mock-access-token"
        assert decrypt_secret(row.encrypted_access_token) == "ya29.mock-access-token"

    # Reusing the same state fails cleanly
    cb_replay = client.post(
        "/api/v1/social/oauth/youtube/callback",
        json={"code": "mock-auth-code", "state": state},
        headers=headers,
    )
    assert cb_replay.status_code == 400

    # 3. Upload, clip, render MP4
    pid = client.post("/api/v1/projects", json={"title": "YT Shorts Pipeline"}, headers=headers).json()["id"]
    vid = _make_sample_video(tmp_path / "yt_src.mp4")
    with vid.open("rb") as fh:
        media_id = client.post(
            f"/api/v1/media/projects/{pid}/upload",
            data={"rights_confirmed": "true"},
            files={"file": ("yt_src.mp4", fh, "video/mp4")},
            headers=headers,
        ).json()["media"]["id"]

    clip_id = client.post(
        f"/api/v1/editor/projects/{pid}/clips",
        json={"media_asset_id": media_id, "title": "Short Clip", "start_ms": 0, "end_ms": 3000},
        headers=headers,
    ).json()["id"]

    render = client.post(
        f"/api/v1/editor/clips/{clip_id}/render",
        json={"preset_name": "fast", "format": "mp4"},
        headers=headers,
    ).json()
    render_asset_id = render["output_asset"]["id"]

    # 4. Idempotent publish job
    pub1 = client.post(
        "/api/v1/publishing/jobs",
        json={
            "render_asset_id": render_asset_id,
            "social_connection_id": conn_id,
            "title": "My Real Short",
            "caption": "Built with ClipForge",
            "hashtags": ["shorts", "ai"],
            "visibility": "public",
            "idempotency_key": "idem-unique-key-1",
        },
        headers=headers,
    )
    assert pub1.status_code == 202, pub1.text
    assert pub1.json()["status"] == "published"

    # Duplicate idempotency_key returns existing job without double-posting
    pub2 = client.post(
        "/api/v1/publishing/jobs",
        json={
            "render_asset_id": render_asset_id,
            "social_connection_id": conn_id,
            "title": "My Real Short",
            "idempotency_key": "idem-unique-key-1",
        },
        headers=headers,
    )
    assert pub2.status_code == 202
    assert pub2.json()["id"] == pub1.json()["id"]

    # 5. Analytics & usage ledger reflect real activity
    ov = client.get("/api/v1/analytics/overview", headers=headers)
    assert ov.status_code == 200
    ov_json = ov.json()
    assert ov_json["totals"]["renders"] == 1
    assert ov_json["totals"]["published_posts"] == 1
    assert ov_json["published_posts"][0]["canonical_url"] == "https://youtube.com/shorts/yt_short_999"

    csv_resp = client.get("/api/v1/analytics/usage-ledger/export", headers=headers)
    assert csv_resp.status_code == 200
    assert "render_completed" in csv_resp.text

    # Admin ops strictly blocked for non-admin user
    assert client.get("/api/v1/analytics/admin/ops", headers=headers).status_code == 403

    get_settings.cache_clear()

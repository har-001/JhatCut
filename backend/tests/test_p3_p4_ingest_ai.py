"""Phase P3 & P4 tests: upload validation, resumable chunks, SSRF URL security, real FFprobe/OpenCV/AI pipeline."""

from pathlib import Path
import subprocess

from fastapi.testclient import TestClient

from app.services.url_import import UnsafeUrlError, UnsupportedSourceError, resolve_url_adapter


def _make_sample_video(dest: Path, duration_sec: int = 8, with_audio: bool = True) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size=1280x720:rate=24:duration={duration_sec}",
    ]
    if with_audio:
        cmd.extend(["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_sec}"])
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast"])
    if with_audio:
        cmd.extend(["-c:a", "aac", "-shortest"])
    cmd.append(str(dest))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest


def _auth_and_project(client: TestClient, email: str):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPass123!", "full_name": "Media Tester"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    proj = client.post(
        "/api/v1/projects",
        json={"title": "Studio Demo Project", "default_language": "en"},
        headers=headers,
    ).json()
    return headers, proj["id"]


def test_upload_validation_and_spoofed_media_rejected(client: TestClient, tmp_path: Path):
    headers, pid = _auth_and_project(client, "ingest1@clipforge.dev")

    # Missing rights confirmation rejected
    r_rights = client.post(
        f"/api/v1/media/projects/{pid}/upload",
        data={"rights_confirmed": "false"},
        files={"file": ("clip.mp4", b"fake", "video/mp4")},
        headers=headers,
    )
    assert r_rights.status_code == 400

    # Disallowed extension rejected
    r_ext = client.post(
        f"/api/v1/media/projects/{pid}/upload",
        data={"rights_confirmed": "true"},
        files={"file": ("script.exe", b"MZ...", "application/octet-stream")},
        headers=headers,
    )
    assert r_ext.status_code == 415

    # Spoofed .mp4 containing plain text fails real ffprobe validation
    r_spoof = client.post(
        f"/api/v1/media/projects/{pid}/upload",
        data={"rights_confirmed": "true"},
        files={"file": ("malicious.mp4", b"not actually a video container", "video/mp4")},
        headers=headers,
    )
    assert r_spoof.status_code == 201
    body = r_spoof.json()
    assert body["media"]["status"] == "failed"
    assert "valid readable video" in (body["media"]["error_message"] or "").lower()


def test_real_upload_resumable_and_ai_pipeline_end_to_end(client: TestClient, tmp_path: Path):
    headers, pid = _auth_and_project(client, "ingest2@clipforge.dev")
    video_path = _make_sample_video(tmp_path / "sample_8s.mp4", duration_sec=8, with_audio=True)
    raw_bytes = video_path.read_bytes()

    # 1. Resumable upload in 2 chunks
    init_resp = client.post(
        f"/api/v1/media/projects/{pid}/upload-sessions",
        json={
            "filename": "sample_8s.mp4",
            "mime_type": "video/mp4",
            "total_bytes": len(raw_bytes),
            "rights_confirmed": True,
        },
        headers=headers,
    )
    assert init_resp.status_code == 201, init_resp.text
    sid = init_resp.json()["id"]

    half = len(raw_bytes) // 2
    c1 = client.put(
        f"/api/v1/media/upload-sessions/{sid}/chunk?offset=0",
        content=raw_bytes[:half],
        headers=headers,
    )
    assert c1.status_code == 200
    assert c1.json()["uploaded_bytes"] == half

    c2 = client.put(
        f"/api/v1/media/upload-sessions/{sid}/chunk?offset={half}",
        content=raw_bytes[half:],
        headers=headers,
    )
    assert c2.status_code == 200
    assert c2.json()["uploaded_bytes"] == len(raw_bytes)

    comp = client.post(f"/api/v1/media/upload-sessions/{sid}/complete", headers=headers)
    assert comp.status_code == 200, comp.text
    media = comp.json()["media"]
    assert media["status"] == "ready"
    assert media["probe"]["width"] == 1280
    assert media["probe"]["height"] == 720
    assert 7500 <= media["probe"]["duration_ms"] <= 8500
    assert media["probe"]["has_audio"] is True
    assert media["thumbnail_url"] is not None
    assert media["preview_url"] is not None

    # Thumbnail & preview signed URLs actually serve non-empty bytes
    assert client.get(media["thumbnail_url"]).status_code == 200
    assert client.get(media["preview_url"]).status_code == 200

    # 2. Trigger AI analysis pipeline (audio extraction, transcription, OpenCV scene detection, highlight discovery)
    ana = client.post(
        f"/api/v1/studio/media/{media['id']}/analyze",
        json={
            "language": "hi-en",
            "target_duration_sec": 6,
            "max_clips": 3,
            "tone": "educational",
        },
        headers=headers,
    )
    assert ana.status_code == 202, ana.text
    job = ana.json()
    assert job["status"] == "succeeded"
    assert job["progress"] == 100

    # Transcript created and editable
    tr = client.get(f"/api/v1/studio/media/{media['id']}/transcript", headers=headers)
    assert tr.status_code == 200
    tr_body = tr.json()
    assert len(tr_body["segments"]) >= 1
    first_seg = tr_body["segments"][0]
    patch_resp = client.patch(
        f"/api/v1/studio/transcripts/{tr_body['id']}/segments",
        json={"segments": [{"id": first_seg["id"], "text": "Edited Hinglish hook line!"}]},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert "Edited Hinglish hook line!" in patch_resp.json()["full_text"]

    # Scenes & subject tracking created
    scenes = client.get(f"/api/v1/studio/media/{media['id']}/scenes", headers=headers)
    assert scenes.status_code == 200
    assert len(scenes.json()) >= 1
    assert "cx" in scenes.json()[0]["subject_track_json"]

    # Candidate clips trace back to source timestamps
    cands = client.get(f"/api/v1/studio/projects/{pid}/candidates", headers=headers)
    assert cands.status_code == 200
    cand_list = cands.json()
    assert len(cand_list) >= 1
    c0 = cand_list[0]
    assert 0 <= c0["start_ms"] < c0["end_ms"] <= media["probe"]["duration_ms"]

    # Selecting candidate promotes it to editable Clip
    sel = client.post(f"/api/v1/studio/candidates/{c0['id']}/select", headers=headers)
    assert sel.status_code == 200
    assert sel.json()["candidate_status"] == "selected"
    assert sel.json()["clip_id"]


def test_url_import_ssrf_and_unsupported_sources(client: TestClient):
    headers, pid = _auth_and_project(client, "ssrf@clipforge.dev")

    for bad_url in [
        "http://127.0.0.1/video.mp4",
        "https://localhost/video.mp4",
        "https://169.254.169.254/latest/meta-data.mp4",
        "file:///etc/passwd",
    ]:
        r = client.post(
            f"/api/v1/media/projects/{pid}/import-url",
            json={"url": bad_url, "rights_confirmed": True},
            headers=headers,
        )
        assert r.status_code == 400, f"Expected SSRF block for {bad_url}, got {r.status_code}"

    # Unsupported website URL is cleanly rejected with 422 (no universal bypass)
    r_unsup = client.post(
        f"/api/v1/media/projects/{pid}/import-url",
        json={"url": "https://example.com/private-reel", "rights_confirmed": True},
        headers=headers,
    )
    assert r_unsup.status_code == 422

    # Unit checks for adapter routing
    yt = resolve_url_adapter("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert yt.adapter == "youtube"
    assert yt.youtube_video_id == "dQw4w9WgXcQ"

    try:
        resolve_url_adapter("https://192.168.1.10/clip.mp4")
        assert False, "Expected UnsafeUrlError for RFC1918 IP"
    except UnsafeUrlError:
        pass

    try:
        resolve_url_adapter("https://instagram.com/reel/abc123")
        assert False, "Expected UnsupportedSourceError"
    except UnsupportedSourceError:
        pass

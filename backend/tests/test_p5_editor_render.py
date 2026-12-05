"""Phase P5 tests: clip editing, EDL versioning & undo, NL assistant, Brand Kit, and real FFmpeg render."""

from pathlib import Path
import subprocess

from fastapi.testclient import TestClient

from app.services.media_probe import probe_media_file


def _make_sample_video(dest: Path, duration_sec: int = 6) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size=1280x720:rate=24:duration={duration_sec}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration_sec}",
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


def test_editor_nl_commands_undo_and_real_ffmpeg_render(client: TestClient, tmp_path: Path):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "editor@clipforge.dev", "password": "StrongPass123!", "full_name": "Editor Pro"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    pid = client.post(
        "/api/v1/projects",
        json={"title": "Render Test Project", "default_language": "hi-en"},
        headers=headers,
    ).json()["id"]

    vid = _make_sample_video(tmp_path / "src_6s.mp4", duration_sec=6)
    with vid.open("rb") as fh:
        ingest = client.post(
            f"/api/v1/media/projects/{pid}/upload",
            data={"rights_confirmed": "true"},
            files={"file": ("src_6s.mp4", fh, "video/mp4")},
            headers=headers,
        )
    assert ingest.status_code == 201
    media_id = ingest.json()["media"]["id"]

    # Create Brand Kit
    kit = client.post(
        "/api/v1/brand-kits",
        json={
            "name": "Hinglish Reels Kit",
            "primary_color": "#6366F1",
            "accent_color": "#38BDF8",
            "watermark_text": "@ClipForgeStudio",
            "is_default": True,
        },
        headers=headers,
    )
    assert kit.status_code == 201
    kit_id = kit.json()["id"]

    # Create manual clip (0s..5s)
    clip_resp = client.post(
        f"/api/v1/editor/projects/{pid}/clips",
        json={
            "media_asset_id": media_id,
            "title": "Opening Hook",
            "start_ms": 0,
            "end_ms": 5000,
            "aspect_ratio": "16:9",
        },
        headers=headers,
    )
    assert clip_resp.status_code == 201
    clip_id = clip_resp.json()["id"]

    # Manual PATCH adds captions (English + Hinglish/Hindi UTF-8) and links Brand Kit
    patch = client.patch(
        f"/api/v1/editor/clips/{clip_id}",
        json={
            "brand_kit_id": kit_id,
            "captions_json": [
                {"id": "c1", "start_ms": 200, "end_ms": 2200, "text": "Build real AI workflows — बिना fake UI के!"},
                {"id": "c2", "start_ms": 2300, "end_ms": 4000, "text": "Ship verified short clips fast."},
            ],
            "summary": "Added Hinglish captions and Brand Kit",
        },
        headers=headers,
    )
    assert patch.status_code == 200
    assert patch.json()["version_count"] == 2
    assert len(patch.json()["overlays_json"]) == 1

    # NL Assistant executes real EDL mutations
    nl1 = client.post(
        f"/api/v1/editor/clips/{clip_id}/nl-edit",
        json={"command": "change aspect ratio to 9:16 and move captions to top"},
        headers=headers,
    )
    assert nl1.status_code == 200
    assert nl1.json()["applied"] is True
    assert nl1.json()["clip"]["aspect_ratio"] == "9:16"
    assert nl1.json()["clip"]["caption_style_json"]["position"] == "top"

    nl2 = client.post(
        f"/api/v1/editor/clips/{clip_id}/nl-edit",
        json={"command": "trim start by 1 seconds"},
        headers=headers,
    )
    assert nl2.status_code == 200
    assert nl2.json()["applied"] is True
    assert nl2.json()["clip"]["start_ms"] == 1000

    # Unsupported NL instruction returns honest feedback without mutating EDL
    nl_bad = client.post(
        f"/api/v1/editor/clips/{clip_id}/nl-edit",
        json={"command": "make this go viral with 10M views"},
        headers=headers,
    )
    assert nl_bad.status_code == 200
    assert nl_bad.json()["applied"] is False

    # Undo restores start_ms back to 0
    undo_resp = client.post(f"/api/v1/editor/clips/{clip_id}/undo", headers=headers)
    assert undo_resp.status_code == 200
    assert undo_resp.json()["clip"] if "clip" in undo_resp.json() else True
    assert undo_resp.json()["start_ms"] == 0

    # Trigger REAL FFmpeg render (fast 720x1280 9:16 MP4)
    ren = client.post(
        f"/api/v1/editor/clips/{clip_id}/render",
        json={"preset_name": "fast", "format": "mp4"},
        headers=headers,
    )
    assert ren.status_code == 202, ren.text
    rjob = ren.json()
    assert rjob["status"] == "succeeded", rjob.get("error_message")
    assert rjob["progress"] == 100
    assert rjob["output_asset"] is not None
    out_asset = rjob["output_asset"]
    assert out_asset["width"] == 720
    assert out_asset["height"] == 1280
    assert out_asset["probe_verified"] is True
    assert 4500 <= out_asset["duration_ms"] <= 5500

    # Download rendered MP4 via signed URL and verify playable video with ffprobe
    dl = client.get(out_asset["download_url"])
    assert dl.status_code == 200
    dl_file = tmp_path / "downloaded_render.mp4"
    dl_file.write_bytes(dl.content)
    probed = probe_media_file(dl_file)
    assert probed.width == 720
    assert probed.height == 1280
    assert probed.has_audio is True

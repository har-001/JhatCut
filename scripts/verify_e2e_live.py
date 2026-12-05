"""Live full-stack E2E smoke test launching real FastAPI + Next.js production servers."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_PYTHON = REPO_ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
if not BACKEND_PYTHON.exists():
    BACKEND_PYTHON = Path(sys.executable)


def _wait_http(url: str, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code < 500:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"Service did not start in time: {url}")


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="clipforge_e2e_", dir=str(REPO_ROOT / "storage")))
    db_file = tmp_dir / "e2e.db"
    vault_dir = tmp_dir / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    sample_mp4 = tmp_dir / "e2e_input.mp4"
    rendered_mp4 = tmp_dir / "e2e_rendered.mp4"

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=1280x720:rate=24:duration=5",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=520:duration=5",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-shortest",
            str(sample_mp4),
        ],
        check=True,
        capture_output=True,
    )

    env_back = os.environ.copy()
    env_back.update(
        {
            "ENVIRONMENT": "development",
            "DATABASE_URL": f"sqlite:///{db_file.as_posix()}",
            "STORAGE_LOCAL_ROOT": str(vault_dir),
            "SECRET_KEY": "e2e-verification-secret-key-minimum-32-chars",
        }
    )

    env_front = os.environ.copy()
    env_front["BACKEND_INTERNAL_URL"] = "http://127.0.0.1:8011"

    back_proc = subprocess.Popen(
        [str(BACKEND_PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8011"],
        cwd=str(REPO_ROOT / "backend"),
        env=env_back,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    front_cmd = "npm.cmd" if os.name == "nt" else "npm"
    front_proc = subprocess.Popen(
        [front_cmd, "run", "start", "--", "--port", "3011"],
        cwd=str(REPO_ROOT),
        env=env_front,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        _wait_http("http://127.0.0.1:8011/api/v1/health", timeout=30)
        _wait_http("http://127.0.0.1:3011/", timeout=30)

        with httpx.Client(base_url="http://127.0.0.1:3011", timeout=30.0) as client:
            # 1. Verify all major Next.js SSR/static routes respond 200
            for route in ["/", "/login", "/register", "/reset-password", "/dashboard", "/studio", "/editor", "/social", "/analytics", "/brand-kit", "/settings"]:
                r = client.get(route)
                assert r.status_code == 200, f"Route {route} returned {r.status_code}"

            # 2. Health via Next.js rewrite proxy
            h = client.get("/api/v1/health")
            assert h.status_code == 200 and h.json()["database"] == "connected"

            # 3. Register, create project, upload MP4 through Next.js proxy
            reg = client.post(
                "/api/v1/auth/register",
                json={"email": "e2e@clipforge.dev", "password": "StrongPass123!", "full_name": "E2E Runner"},
            )
            assert reg.status_code == 201, reg.text
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            pid = client.post("/api/v1/projects", json={"title": "Live E2E Project"}, headers=headers).json()["id"]
            with sample_mp4.open("rb") as fh:
                ing = client.post(
                    f"/api/v1/media/projects/{pid}/upload",
                    data={"rights_confirmed": "true"},
                    files={"file": ("e2e_input.mp4", fh, "video/mp4")},
                    headers=headers,
                )
            assert ing.status_code == 201, ing.text
            job_id = ing.json()["job_id"]
            media_id = ing.json()["media"]["id"]

            # Poll async background thread probe job
            for _ in range(30):
                st = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
                if st["status"] in ("succeeded", "failed"):
                    assert st["status"] == "succeeded", st
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError("Media probe async job timed out")

            # 4. Run async AI analysis job
            ana = client.post(
                f"/api/v1/studio/media/{media_id}/analyze",
                json={"language": "en", "target_duration_sec": 5, "max_clips": 2},
                headers=headers,
            ).json()
            last_st = None
            for _ in range(120):
                st = client.get(f"/api/v1/jobs/{ana['id']}", headers=headers).json()
                last_st = st
                if st["status"] in ("succeeded", "failed"):
                    assert st["status"] == "succeeded", st
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError(f"AI analysis async job timed out; last state: {last_st}")

            cands = client.get(f"/api/v1/studio/projects/{pid}/candidates", headers=headers).json()
            assert len(cands) >= 1
            clip_id = client.post(f"/api/v1/studio/candidates/{cands[0]['id']}/select", headers=headers).json()["clip_id"]

            # 5. NL edit + async FFmpeg render + download verified MP4 via signed URL
            nl = client.post(
                f"/api/v1/editor/clips/{clip_id}/nl-edit",
                json={"command": "change aspect ratio to 9:16 and add watermark @E2E"},
                headers=headers,
            )
            assert nl.status_code == 200 and nl.json()["applied"] is True

            ren = client.post(
                f"/api/v1/editor/clips/{clip_id}/render",
                json={"preset_name": "fast", "format": "mp4"},
                headers=headers,
            ).json()
            r_id = ren["id"]
            for _ in range(60):
                rj = client.get(f"/api/v1/editor/renders/{r_id}", headers=headers).json()
                if rj["status"] in ("succeeded", "failed"):
                    assert rj["status"] == "succeeded", rj
                    dl = client.get(rj["output_asset"]["download_url"])
                    assert dl.status_code == 200
                    rendered_mp4.write_bytes(dl.content)
                    break
                time.sleep(0.5)
            else:
                raise TimeoutError("Render async job timed out")

            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(rendered_mp4)],
                capture_output=True,
                text=True,
                check=True,
            )
            assert "720,1280" in probe.stdout
            print("LIVE E2E VERIFICATION PASSED: All 11 routes, proxy, async probe, AI analysis, NL edit, and 720x1280 MP4 render verified!")
    finally:
        front_proc.terminate()
        back_proc.terminate()
        try:
            front_proc.wait(timeout=5)
        except Exception:
            front_proc.kill()
        try:
            back_proc.wait(timeout=5)
        except Exception:
            back_proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()

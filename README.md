# ClipForge AI (`JhatCut`)

AI-assisted long-form video repurposing, editing, FFmpeg rendering, and authorized social publishing platform.

> **Working Name Note:** The repository is named `JhatCut` and uses `ClipForge AI` as the default working brand name (configurable via `NEXT_PUBLIC_APP_NAME` / `APP_NAME` and `src/features/shared/brand.ts`).

---

## Implemented Architecture

- **Frontend (`src/`):** Next.js 15 (App Router, TypeScript) + Tailwind CSS + Three.js / React Three Fiber (`StudioCinemaStage` with `prefers-reduced-motion` and 2D WebGL fallback).
- **Backend (`backend/`):** Python FastAPI + SQLAlchemy 2.0 + Alembic migrations (`backend/alembic/`) + persistent background worker (`backend/app/workers/runner.py`).
- **Media & AI Pipeline (`backend/app/services/`):**
  - FFprobe stream & container validation (`media_probe.py`) + JPEG thumbnails + H.264 preview proxies.
  - Resumable chunked & multipart private uploads + SSRF-hardened URL adapters (`url_import.py`).
  - FFmpeg audio extraction + Faster-Whisper / Gemini / acoustic-VAD transcription supporting English, Hindi, and Hinglish (`transcriber.py`).
  - OpenCV scene-cut & face/subject center tracking (`scene_detector.py`).
  - Timestamp-grounded highlight discovery & metadata generation (`highlight_ranker.py`).
  - Natural-language EDL editing engine (`nl_editor.py`) + isolated FFmpeg ASS subtitle burn-in & aspect-ratio crop renderer (`renderer.py`).
- **Security & Social Publishing (`backend/app/services/social/`):**
  - Bcrypt password hashing, JWT access tokens, rotating hashed refresh tokens, and workspace-scoped RBAC.
  - Private object vault (`storage/private/` locally, S3-compatible interface for production) served via expiring HMAC-SHA256 signed URLs with HTTP Range support.
  - Fernet-encrypted OAuth2 adapters for YouTube, Instagram, Facebook, TikTok, LinkedIn, and X (never fakes unconfigured connections).

---

## Local Setup (Windows PowerShell)

### Prerequisites
- Node.js `>= 20` and npm
- Python `3.12`
- `ffmpeg` and `ffprobe` on system `PATH`
- Optional: `yt-dlp` on `PATH` for permitted public YouTube URL imports

### 1. Environment Configuration
```powershell
Copy-Item .env.example .env
```
Keep `.env` strictly local (already excluded by `.gitignore`).

### 2. Backend Setup & Database Migration
```powershell
python -m venv --system-site-packages backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Push-Location backend
.\.venv\Scripts\alembic.exe upgrade head
Pop-Location
```

### 3. Frontend Setup
```powershell
npm ci
```

### 4. Start Development Servers
Run both FastAPI (`http://127.0.0.1:8000`) and Next.js (`http://127.0.0.1:3000`):
```powershell
.\scripts\dev.ps1
```
Or run separately in two terminals:
```powershell
# Terminal 1 (Backend API)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 (Frontend Web)
npm run dev
```

---

## Local Setup (macOS / Linux)

```bash
cp .env.example .env
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
(cd backend && .venv/bin/alembic upgrade head)
npm ci
chmod +x scripts/dev.sh
./scripts/dev.sh
```

---

## Verification & Automated Tests

```powershell
# Backend pytest suite (Auth, Projects, Storage Security, Upload, SSRF, AI Pipeline, FFmpeg Render, Social OAuth/Publish, Analytics)
Push-Location backend
.\.venv\Scripts\pytest.exe -v
Pop-Location

# Frontend checks & production build
npm run typecheck
npm run lint
npm run build
```

---

## Docker Production Stack

Configure strong secrets (`SECRET_KEY`, `ENCRYPTION_KEY`, `POSTGRES_PASSWORD`) in `.env`, then launch PostgreSQL 16, Redis 7, FastAPI backend, standalone background worker, and Next.js frontend:

```bash
docker compose up -d --build
```

See [docs/CLOUD_DEPLOYMENT_GUIDE.md](docs/CLOUD_DEPLOYMENT_GUIDE.md) for the complete step-by-step Cloud Deployment Plan & copy-paste guide (Neon/Render Postgres, Cloudflare R2, Upstash Redis, Render Worker, and Vercel), plus [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md).

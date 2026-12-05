# Codebase Audit Report (Phase P0)

**Date:** 2026-12-05  
**Repository:** `https://github.com/har-001/JhatCut.git` (`main` branch, commit `c3108e8`)  
**Audited Path:** `C:\Users\harsh_2pgm3oe\OneDrive\Documents\Coding\Project\JhatCut`

## 1. Existing Repository Baseline

- **Tracked files at audit time:**
  - `README.md` (2 lines: `# JhatCut`, `Website`)
- **Untracked local reference kit (must stay excluded from Git):**
  - `ClipForge_AI_Complete_Build_Kit/ClipForge_AI_Build_Kit/` (PRD, Visual Design Spec, Architecture, Roadmap, AI Video Engine, Social Publishing, Setup Guide, Checklist, Project Memory, and 2 reference PNGs)
- **Existing framework/backend/database/auth:** None present yet (`package.json`, `pyproject.toml`, `requirements.txt`, migrations, and `src/` do not exist at initial commit `c3108e8`).
- **Baseline tests/builds:** No existing code or test suites to run prior to Phase P1 bootstrap.

## 2. Host Environment & Verified Tooling

| Tool / Runtime | Verified Status | Notes |
|---|---|---|
| Node.js / npm | `v24.22.1` / `11.19.1` | Ready for Next.js + TypeScript + Tailwind + R3F frontend |
| Python | `3.12.10` (`pip`, `uv`) | Global packages already include `fastapi`, `uvicorn`, `SQLAlchemy`, `psycopg2-binary`, `redis`, `opencv-python-headless`, `torch`, `transformers`, `sentence-transformers`, `google-genai`, `youtube-transcript-api`, `cryptography`, `PyJWT`, `bcrypt`, `httpx` |
| FFmpeg / FFprobe | `N-127043-g5a54fcf75e` | Installed on PATH; ready for media probe, audio extraction, thumbnails, proxies, ASS subtitle burn-in, and crop/render |
| yt-dlp | Installed on PATH | Available for authorized/public supported URL adapter fallback |
| GPU | NVIDIA GeForce RTX 3050 (4GB VRAM) | CUDA-capable local hardware available |
| Docker | `29.9.3` installed; `com.docker.service` stopped | Docker Compose definition will be provided; local execution must work cleanly without requiring Docker Desktop daemon |
| Git / GitHub | `origin -> https://github.com/har-001/JhatCut.git` | Authenticated via Windows Git Credential Manager (`har-001`) |
| MCP Servers | `StitchMCP`, `cloudrun`, `firebase-mcp-server`, `genkit-mcp-server`, `gmp-code-assist`, `rea` | `StitchMCP` verified responsive (`list_projects` succeeded) |

## 3. Architectural Adaptation Map

Because the repository currently contains only `README.md`, we are bootstrapping the Build Kit's recommended architecture directly inside this repository without creating any duplicate repository or parallel starter project:

- **Frontend (`src/` at repo root):** Next.js (App Router, TypeScript) + Tailwind CSS + Three.js / React Three Fiber (`@react-three/fiber`, `@react-three/drei`) with progressive lazy loading, DPR capping, `prefers-reduced-motion` support, and 2D fallback.
- **Backend (`backend/`):** Python FastAPI + SQLAlchemy 2.0 (supports PostgreSQL in production/Docker and WAL-mode SQLite out-of-the-box locally) + Alembic migrations + Pydantic v2 + isolated background job worker (`backend/app/workers/`) with optional Redis/Celery mode.
- **Private Storage (`storage/` gitignored locally, S3/R2 adapter in production):** HMAC-SHA256 signed short-lived stream/download tokens; raw files never publicly served without ownership verification.
- **Documentation (`docs/`):** Tracked project memory, architecture, API contracts, verification evidence, and screenshots. `ClipForge_AI_Complete_Build_Kit/` remains untracked via `.gitignore`.

## 4. Risks & Mitigation

1. **Product Branding Name (`JhatCut` vs `ClipForge AI`):** Repo is named `JhatCut` while Master Execution Prompt and Build Kit use `ClipForge AI` (`D-006`). Mitigation: centralize brand name/copy in `src/features/shared/brand.ts` and backend config (`APP_NAME`, default `ClipForge AI`), making owner rebranding trivial.
2. **No Pre-Configured External API Keys:** No `OPENAI_API_KEY`, `GEMINI_API_KEY`, or OAuth client keys exist in environment variables yet. Mitigation: support local FFmpeg/OpenCV/Whisper/NLP execution out-of-the-box alongside pluggable hosted LLM/Whisper and official OAuth adapters that truthfully report unconfigured credentials rather than faking results.
3. **Instagram Reference Access:** Chrome DevTools connection (`DevToolsActivePort`) was unavailable and Instagram requires login (`accounts/login`) for video playback. Mitigation: documented exact public `og:title`/`og:description` metadata observed via HTTP and logged unverified video playback honestly in `REFERENCE_REVIEW_LOG.md`.
4. **Build Kit Exclusion:** Prevent accidental commits of `ClipForge_AI_Complete_Build_Kit/`, `.env`, `storage/`, `.venv/`, and media binaries via `.gitignore` verified before every commit.

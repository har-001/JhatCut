# Architecture and Product Decisions

| ID | Decision | Status | Rationale / Notes |
|---|---|---|---|
| D-001 | Build inside `har-001/JhatCut` repository | Active | Existing repo only contained `README.md`; preserving history on `main`. |
| D-002 | Exclude `ClipForge_AI_Complete_Build_Kit/` via `.gitignore` | Active | Build Kit must remain local reference only and never be pushed to GitHub. |
| D-003 | Frontend: Next.js (App Router, TypeScript) + Tailwind CSS + Three.js / React Three Fiber | Active | Matches Build Kit architecture diagram (`clipforge_buildkit_reference.png`), Node `v24.22.1` verified. |
| D-004 | Backend: Python FastAPI + SQLAlchemy 2.0 + Alembic | Active | Matches Build Kit architecture and leverages Python `3.12.10` + `ffmpeg` + `opencv` + `torch` on host. |
| D-005 | Dual-mode DB (PostgreSQL in Docker/prod, SQLite WAL locally) & Queue (Redis/Celery optional + persistent DB-backed async worker) | Active | Ensures full production readiness via `docker-compose.yml` while remaining 100% runnable & testable locally without requiring Docker Desktop daemon. |
| D-006 | Brand configurability (`ClipForge AI` default, repo `JhatCut`) | Proposed | Pending owner confirmation on final public product name & domain. |
| D-007 | Private local object vault with HMAC-SHA256 signed URLs + S3 adapter | Active | Prevents unauthenticated file exposure and matches private-bucket security model. |
| D-008 | Pluggable AI providers (Local Whisper/OpenCV/NLP + optional Gemini/OpenAI) | Active | Guarantees real transcription, scene cuts, reframing, and clip discovery even without paid API keys; upgrades seamlessly when keys are configured. |
| D-009 | Official Social API adapters with Fernet-encrypted OAuth tokens | Active | Real OAuth2 + API flows for YouTube, Instagram, Facebook, TikTok, LinkedIn, X; blocks/labels unconfigured client IDs instead of faking connections. |
| D-010 | Dynamic Next.js runtime API proxy (`/api/v1/[...path]/route.ts`) | Active | Replaces build-time `next.config.mjs` rewrites so `BACKEND_INTERNAL_URL` resolves dynamically at runtime in Docker, staging, and local E2E ports. |
| D-011 | Unified S3/R2 + Local `StorageService` (`boto3`) & Redis external worker queue | Active | Enables stateless cloud backend + dedicated FFmpeg worker + Cloudflare R2/S3 HTTPS presigned URLs (required for multi-container scale and Instagram Reels API) while keeping zero-config local disk vault intact. |

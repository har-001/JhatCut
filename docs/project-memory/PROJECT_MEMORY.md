# Project Memory

## Product Identity
- **Working Name:** ClipForge AI (configurable via `APP_NAME` / `src/features/shared/brand.ts`; repository name is `JhatCut` — confirm final brand name with owner).
- **Mission:** End-to-end AI short-form video repurposing, editing, rendering, and authorized social publishing SaaS.
- **Repository:** `https://github.com/har-001/JhatCut.git` (`main`)

## Owner Non-Negotiable Directives
1. Build inside the existing repository (`JhatCut`); never create a separate project.
2. Keep `ClipForge_AI_Complete_Build_Kit/` strictly local and excluded from GitHub (`.gitignore`).
3. Keep all generated codebase, scripts, tests, and living documentation inside the workspace (`C:\Users\harsh_2pgm3oe\OneDrive\Documents\Coding\Project\JhatCut`), never in temp/cache directories.
4. No fake AI, fake uploads, fake analytics, fake OAuth connections, fake progress bars, or placeholder-only buttons.
5. Studio-grade, modern, realistic 3D UI — avoid AI slop (no gratuitous purple gradients, neon glow buttons, emoji clutter, or generic template cards).
6. Regular verified commits and pushes to GitHub after each meaningful milestone.

## Phase Progress Tracker
- **P0 — Discovery & Audit:** `COMPLETED` (`67da0b5`)
- **P1 — Foundation:** `COMPLETED` (`22245a0`) — FastAPI, SQLAlchemy 2.0, reversible Alembic migration `82acbd73b0b9`, bcrypt/JWT/refresh-rotation auth, password reset, account deletion, workspace-scoped projects, HMAC signed storage with HTTP Range.
- **P2 — Design System & Core UI:** `COMPLETED` (`fef8b74`) — Next.js 15 App Router, Tailwind CSS, Three.js / React Three Fiber `StudioCinemaStage` with 2D fallback & `prefers-reduced-motion`, Landing, Auth pages, Dashboard, Settings.
- **P3 — Media Ingestion:** `COMPLETED` (`bfc35ad`) — Resumable chunked + multipart uploads, FFprobe stream validation, thumbnails & proxies, SSRF-hardened YouTube/direct-media URL adapters.
- **P4 — AI Analysis & Clip Candidates:** `COMPLETED` (`bfc35ad`) — FFmpeg audio extraction & RMS energy, Whisper/Gemini/acoustic-VAD transcription for EN/HI/Hinglish with transcript editor, OpenCV scene & subject tracking, highlight candidate ranker, AI Studio UI.
- **P5 — Editing & Rendering:** `COMPLETED` (`3b60bc5`) — Non-destructive EDL versioning & undo, natural-language EDL edit engine, ASS UTF-8 captions, aspect-ratio subject crop + watermark FFmpeg renderer with real `-progress` & post-render FFprobe validation, Brand Kits, Video Editor UI.
- **P6 — Social Integrations:** `COMPLETED` — Official OAuth2 adapters (YouTube, Instagram, Facebook, TikTok, LinkedIn, X) with PKCE, CSRF state validation, Fernet token encryption at rest, token refresh, disconnect/revoke, honest unconfigured state.
- **P7 — Publishing & Scheduling:** `COMPLETED` — Platform metadata suggestions, idempotent publish queue, scheduling, retry reconciliation, publish history, Social Hub UI.
- **P8 — Analytics, Usage & Billing Foundation:** `COMPLETED` — Server-enforced storage & monthly processing minute quotas, itemized usage ledger + CSV export, verified-only platform metrics sync, Admin ops endpoint, Analytics UI.
- **P9 — Hardening & Launch:** `COMPLETED` — Runtime Next.js API proxy route (`/api/v1/[...path]`), cloud-ready S3/R2 `boto3` storage & presigned URLs, Redis external worker queue + scheduled post polling, Cloud Postgres URI normalization, Render Blueprint (`render.yaml`), Docker Compose stack, Windows/Linux dev scripts, Cloud Deployment Plan & Copy-Paste Guide (`docs/CLOUD_DEPLOYMENT_GUIDE.md`), full pytest + live E2E smoke test.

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
- **P0 — Discovery & Audit:** `COMPLETED` (67da0b5)
- **P1 — Foundation:** `COMPLETED` (FastAPI + SQLAlchemy 2.0 + reversible Alembic migration `82acbd73b0b9` + bcrypt/JWT/refresh-rotation auth + password reset + account deletion + workspace-scoped projects + HMAC signed private storage with HTTP Range + pytest suite 5/5 passed)
- **P2 — Design System & Core UI:** `COMPLETED` (Next.js App Router + Tailwind + Three.js/R3F 3D Studio Stage with 2D fallback & reduced-motion toggle, Landing, Login, Register, Reset Password, Dashboard, Settings; tsc/eslint/next build passed)
- **P3 — Media Ingestion:** `COMPLETED` (Resumable chunked + multipart local upload, FFprobe container/stream verification, thumbnails & proxy generation, SSRF-hardened YouTube/direct-media URL adapters, signed private streaming; pytest verified)
- **P4 — AI Analysis & Clip Candidates:** `COMPLETED` (FFmpeg audio extraction & RMS energy, Whisper/Gemini/VAD transcription for EN/HI/Hinglish with transcript correction API, OpenCV scene & speaker subject tracking, highlight discovery, AI Studio UI; 8/8 pytest + next build passed)
- **P5 — Editing & Rendering:** `IN PROGRESS`
- **P5 — Editing & Rendering:** `PENDING`
- **P6 — Social Integrations:** `PENDING`
- **P7 — Publishing & Scheduling:** `PENDING`
- **P8 — Analytics, Usage & Billing Foundation:** `PENDING`
- **P9 — Hardening & Launch:** `PENDING`

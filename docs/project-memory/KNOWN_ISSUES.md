# Known Issues and Open Owner Decisions

## Technical / Environment Observations
1. **Docker Desktop Service Stopped:** `com.docker.service` is stopped on the host machine. Local development and automated testing therefore default to SQLite WAL + persistent background worker process + local private disk vault (`storage/`), with full PostgreSQL/Redis/MinIO support wired via `docker-compose.yml` and environment config.
2. **Instagram Reference Reels Video Playback Unverified:** Chrome remote debugging (`DevToolsActivePort`) was unavailable and Instagram's login gate (`accounts/login`) restricts full video playback for automated requests. Public `og:title`/`og:description` metadata was logged honestly in `REFERENCE_REVIEW_LOG.md`; reels #2 and #3 exposed no public metadata. Owner screen captures/recordings are needed to inspect visual motion inside those reels.
3. **External API & OAuth Credentials Not Yet Provided:** No `GEMINI_API_KEY`, `OPENAI_API_KEY`, `YOUTUBE_CLIENT_ID`, `META_APP_ID`, `TIKTOK_CLIENT_KEY`, `LINKEDIN_CLIENT_ID`, `X_CLIENT_ID`, or Stripe keys are configured in host environment variables. Hosted AI and social publishing adapters will validate configuration cleanly and explain exactly what environment keys/app review approvals are required to activate live external calls.

## Pending Owner Decisions
- Final product branding (`ClipForge AI` vs `JhatCut`) and domain name.
- Priority social platform for live OAuth app creation & app review (YouTube Data API / Meta Instagram Reels / TikTok Content Posting).
- Production hosting targets (Vercel/Cloud Run/Railway/S3/R2) and live payment provider (Stripe / Razorpay).

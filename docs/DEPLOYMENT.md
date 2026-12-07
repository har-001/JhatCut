# Deployment, Operations & Release Runbook

> **Full Step-by-Step Cloud Guide (Neon/Render Postgres + Cloudflare R2 + Upstash Redis + Render/Railway + Vercel):**  
> See [docs/CLOUD_DEPLOYMENT_GUIDE.md](CLOUD_DEPLOYMENT_GUIDE.md) for copy-paste environment variables, CORS JSON, and dashboard steps.

## 1. Production Environment Secrets
Generate dedicated secrets (never reuse dev defaults):
```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```
Set `ENVIRONMENT=production`, `DATABASE_URL=postgresql+psycopg2://...`, and configure private object storage (`STORAGE_BACKEND=s3` or persistent encrypted volume).

## 2. Database Migrations & Rollback
```bash
cd backend
alembic upgrade head
# Rollback one revision if needed:
alembic downgrade -1
```
Always run `pg_dump` backups prior to applying schema migrations in production.

## 3. Activating Official Social Publishing
Each platform requires an owner-registered developer app and platform approval:
1. **YouTube:** Create Google Cloud OAuth 2.0 Web client (`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`), enable YouTube Data API v3, set callback `${FRONTEND_URL}/social/callback?platform=youtube`.
2. **Instagram & Facebook:** Create Meta App (`META_APP_ID`, `META_APP_SECRET`), link IG Professional account to FB Page, request `instagram_content_publish` / `pages_manage_posts` review. Note: Instagram Reels API pulls videos from a publicly accessible HTTPS URL (configure S3/R2 signed HTTPS URLs in production).
3. **TikTok:** Register TikTok Developer App (`TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`) with Content Posting API. Unaudited apps upload to Creator Inbox drafts until Direct Post review passes.
4. **LinkedIn & X:** Configure `LINKEDIN_CLIENT_ID`/`SECRET` (Share on LinkedIn) and `X_CLIENT_ID`/`SECRET` (Basic/Pro API entitlement for media upload).

## 4. Security & Reliability Guardrails
- `ClipForge_AI_Complete_Build_Kit/`, `.env`, `storage/`, and `.venv/` are excluded via `.gitignore`.
- SSRF protections in `url_import.py` enforce HTTPS and block loopback/RFC1918/link-local IPs across DNS resolution and HTTP redirects.
- Private media/renders are served solely through expiring HMAC-SHA256 signed URLs.
- Background jobs run asynchronously with timeouts, FFprobe integrity checks, cancellation flags, and idempotency keys.

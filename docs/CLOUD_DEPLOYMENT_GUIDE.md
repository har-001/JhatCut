# ClipForge AI (`JhatCut`) — Cloud Deployment Plan & Step-by-Step Manual Guide

This guide takes you from zero to a **100% live cloud deployment** (Cloud Database + Cloud Object Storage + Cloud Redis + FastAPI Backend + Dedicated FFmpeg/AI Worker + Next.js Frontend).

Every command, field name, and JSON snippet below is ready for direct **copy-paste**.

---

## Part 1: Recommended Cloud Architecture Plan

| Layer | Recommended Cloud Service | Why This Choice | Free / Starter Tier? |
|---|---|---|---|
| **1. Source Code** | GitHub (`har-001/JhatCut`) | Already connected and updated on `main` | Free |
| **2. Cloud Database** | **Neon** (`neon.tech`) or **Render PostgreSQL** or **Supabase** | Managed PostgreSQL 16 (supports Alembic migrations directly) | Neon / Supabase have Free tiers |
| **3. Private Video Storage** | **Cloudflare R2** (`dash.cloudflare.com`) | S3-compatible, **zero egress fees** for video streaming, gives real `https://` presigned URLs (required by Instagram Reels API) | 10 GB Free/month |
| **4. Cloud Redis Queue** | **Upstash Redis** (`upstash.com`) or **Render Key Value** | Fast job wakeup between Backend API and Dedicated FFmpeg Worker | Upstash has Free tier |
| **5. Backend API + FFmpeg Worker** | **Render** (`render.com` via `render.yaml`) or **Railway** (`railway.app`) | Runs Docker with `ffmpeg`, `ffprobe`, Python `faster-whisper`, and OpenCV without serverless timeouts | Render/Railway paid starter recommended for FFmpeg RAM (~1-2 GB) |
| **6. Frontend Web App** | **Vercel** (`vercel.com`) | Best-in-class hosting for Next.js 15 App Router + Three.js/R3F | Free Hobby tier |
| **7. Hosted AI (Optional)** | **Google Gemini API** (`aistudio.google.com`) | Upgrades English/Hindi/Hinglish transcription & NL editing beyond local models | Gemini Free / Pay-as-you-go |

> **Important Note on Vercel + Long Video Processing:**
> Do **not** deploy Python FastAPI/FFmpeg on Vercel Serverless (it lacks FFmpeg and hits short timeouts). Deploy **only the Next.js Frontend on Vercel**, and deploy **FastAPI Backend + FFmpeg Worker on Render or Railway** using [backend/Dockerfile](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/backend/Dockerfile).

---

## Part 2: Step-by-Step Manual Setup (Copy-Paste Ready)

### Step 1: Generate Your Two Production Security Keys (On Your PC)

Open PowerShell in your project folder (`C:\Users\harsh_2pgm3oe\OneDrive\Documents\Coding\Project\JhatCut`) and run:

```powershell
.\backend\.venv\Scripts\python.exe scripts\generate_secrets.py
```

Keep that terminal output open — you will paste those exact `SECRET_KEY=...` and `ENCRYPTION_KEY=...` values in Steps 5 and 6.

---

### Step 2: Set Up Cloud PostgreSQL Database (Neon Example — Free & Fast)

1. Go to `https://console.neon.tech` and sign in with GitHub.
2. Click **Create Project**:
   - **Project name:** `clipforge-prod`
   - **Postgres version:** `16`
   - **Region:** Pick closest to your users (e.g., `AWS ap-southeast-1 (Singapore)` for India).
3. Click **Connect** -> copy the **Connection string** (Pooled or Direct). It looks like:
   ```text
   postgresql://neondb_owner:YOUR_PASSWORD@ep-xxxx.ap-southeast-1.aws.neon.tech/neondb?sslmode=require
   ```
   *(Save this as your `DATABASE_URL`. Note: the backend automatically normalizes `postgres://` or `postgresql://` to `postgresql+psycopg2://`.)*

*(Alternative: If using **Render Blueprint** in Step 5, Render creates `clipforge-db` automatically for you!)*

---

### Step 3: Set Up Private Cloud Video Storage (Cloudflare R2 — Zero Egress Fees)

1. Go to `https://dash.cloudflare.com` -> left sidebar **R2 Object Storage** -> **Create bucket**.
   - **Bucket name:** `clipforge-private-vault`
   - **Location:** Automatic (or APAC)
   - Keep **Public Access OFF** (private by default — our app serves videos via short-lived S3v4 presigned URLs!).
2. Go to the bucket's **Settings** tab -> scroll to **CORS Policy** -> click **Add CORS policy** and paste this exact JSON *(replace `https://your-app.vercel.app` after Step 6, or include both localhost & your Vercel domain)*:

```json
[
  {
    "AllowedOrigins": [
      "http://localhost:3000",
      "https://your-app.vercel.app"
    ],
    "AllowedMethods": [
      "GET",
      "HEAD"
    ],
    "AllowedHeaders": [
      "Range",
      "Content-Type"
    ],
    "ExposeHeaders": [
      "Content-Range",
      "Content-Length",
      "Accept-Ranges"
    ],
    "MaxAgeSeconds": 3600
  }
]
```

3. Go back to **R2 Object Storage Overview** -> right panel **Manage R2 API Tokens** -> **Create API Token**:
   - **Token name:** `clipforge-prod-rw`
   - **Permissions:** `Object Read & Write`
   - **Specify bucket:** Apply to `clipforge-private-vault`
4. Copy and save these 4 values from the confirmation screen:
   - `S3_ACCESS_KEY` = *(Access Key ID)*
   - `S3_SECRET_KEY` = *(Secret Access Key)*
   - `S3_ENDPOINT_URL` = `https://<YOUR_CLOUDFLARE_ACCOUNT_ID>.r2.cloudflarestorage.com`
   - `S3_BUCKET` = `clipforge-private-vault`
   - `S3_REGION` = `auto`

---

### Step 4: Set Up Cloud Redis Queue (Upstash — Optional if using Render Blueprint)

1. Go to `https://console.upstash.com` -> **Create Database**:
   - **Name:** `clipforge-queue`
   - **Region:** Same region as your backend (e.g., Singapore `ap-southeast-1`)
2. Copy the **Redis URL** (`rediss://default:...@....upstash.io:6379`).
   - Save this as `REDIS_URL`.

---

### Step 5: Deploy Backend API + Dedicated FFmpeg Worker + Cloud DB/Redis on Render

Our repository already includes [render.yaml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/render.yaml) and [backend/Dockerfile](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/backend/Dockerfile) configured with FFmpeg, OpenCV, Faster-Whisper, and Alembic auto-migration.

#### Option A — Using Render Blueprint (`render.yaml`, Recommended)
1. Go to `https://dashboard.render.com` -> **New +** -> **Blueprint**.
2. Connect GitHub repository `har-001/JhatCut` (branch `main`).
3. Render reads `render.yaml` and creates:
   - `clipforge-db` (PostgreSQL)
   - `clipforge-redis` (Redis)
   - `clipforge-backend` (FastAPI Web Service)
   - `clipforge-worker` (Dedicated Background Worker running `python -m app.workers.runner`)
4. When prompted for `sync: false` environment variables on **both** `clipforge-backend` and `clipforge-worker`, paste these exact values:

| Key | Value to Paste |
|---|---|
| `ENVIRONMENT` | `production` |
| `STORAGE_BACKEND` | `s3` |
| `WORKER_INLINE_FALLBACK` | `false` |
| `SECRET_KEY` | *(paste generated `SECRET_KEY` from Step 1 — must match between backend & worker!)* |
| `ENCRYPTION_KEY` | *(paste generated `ENCRYPTION_KEY` from Step 1 — must match between backend & worker!)* |
| `S3_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` |
| `S3_BUCKET` | `clipforge-private-vault` |
| `S3_ACCESS_KEY` | *(paste R2 Access Key ID)* |
| `S3_SECRET_KEY` | *(paste R2 Secret Access Key)* |
| `S3_REGION` | `auto` |
| `FRONTEND_URL` | `https://your-app.vercel.app` *(update right after Step 6)* |
| `CORS_ORIGINS` | `https://your-app.vercel.app` *(update right after Step 6)* |
| `GEMINI_API_KEY` | *(optional — paste from `https://aistudio.google.com/apikey`)* |

5. Wait for `clipforge-backend` to show **Live**, and copy its public URL (for example: `https://clipforge-backend.onrender.com`).
6. Test in browser: open `https://clipforge-backend.onrender.com/api/v1/health` — verify `"status": "ok"`, `"database": "connected"`, `"s3_configured": true`, `"redis_connected": true`, `"ffmpeg": true`.

> **Important Note if deploying Backend on Railway instead of Render:**
> Create two services pointing to `har-001/JhatCut` using `backend/Dockerfile`:
> - Service 1 (`backend`): default start command (`sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"`)
> - Service 2 (`worker`): override Start Command with `python -m app.workers.runner`
> Attach Railway Postgres (`DATABASE_URL`) and Railway Redis (`REDIS_URL`) to both services, and paste the same env table above!

*(Note for `backend/Dockerfile` on platforms that inject dynamic `$PORT`: Render/Railway set `PORT` env var or expose `8000`; in Render Dashboard for Docker services, port `8000` matches `EXPOSE 8000` automatically.)*

---

### Step 6: Deploy Next.js Frontend on Vercel

1. Go to `https://vercel.com/new` -> **Import Git Repository** -> select `har-001/JhatCut`.
2. Configure Build Settings:
   - **Framework Preset:** `Next.js`
   - **Root Directory:** `./` (leave as root)
3. Expand **Environment Variables** and add these exact rows:

| Name | Value to Paste |
|---|---|
| `BACKEND_INTERNAL_URL` | `https://clipforge-backend.onrender.com` *(your live Step 5 backend URL — no trailing slash!)* |
| `NEXT_PUBLIC_API_URL` | `https://clipforge-backend.onrender.com/api/v1` *(recommended so large video chunk uploads & downloads go directly to FastAPI without Vercel serverless limits!)* |
| `NEXT_PUBLIC_APP_NAME` | `ClipForge AI` *(or `JhatCut`)* |

4. Click **Deploy**.
5. Once live, copy your Vercel URL (e.g., `https://jhatcut.vercel.app`).
6. Go back and paste `https://jhatcut.vercel.app` into:
   - Render `clipforge-backend` -> `FRONTEND_URL` and `CORS_ORIGINS` (and `BACKEND_URL=https://clipforge-backend.onrender.com`)
   - Cloudflare R2 bucket -> **CORS Policy** -> `AllowedOrigins`

---

### Step 7: Optional — Activate AI & Social OAuth Integrations in Cloud

Only add these env vars on **Render (`clipforge-backend` and `clipforge-worker`)** when you want live external AI / Social publishing:

1. **Google Gemini AI (Better Hinglish/Hindi ASR & NL Editing):**
   - Get key at `https://aistudio.google.com/apikey`
   - Add to backend + worker env: `GEMINI_API_KEY=<YOUR_KEY>`
2. **YouTube Shorts OAuth:**
   - Google Cloud Console -> APIs & Services -> Enable **YouTube Data API v3**
   - Create OAuth 2.0 Web Client ID -> Authorized Redirect URI:
     ```text
     https://jhatcut.vercel.app/social/callback?platform=youtube
     ```
   - Add to backend + worker env: `YOUTUBE_CLIENT_ID=...` and `YOUTUBE_CLIENT_SECRET=...`
3. **Instagram Reels & Facebook Pages OAuth:**
   - `developers.facebook.com` -> Create App -> Facebook Login for Business -> Valid OAuth Redirect URIs:
     ```text
     https://jhatcut.vercel.app/social/callback?platform=instagram
     https://jhatcut.vercel.app/social/callback?platform=facebook
     ```
   - Add `META_APP_ID=...` and `META_APP_SECRET=...`
4. **TikTok / LinkedIn / X:**
   - Set callback URL to `https://jhatcut.vercel.app/social/callback?platform=<tiktok|linkedin|x>` and populate `TIKTOK_CLIENT_KEY`/`SECRET`, `LINKEDIN_CLIENT_ID`/`SECRET`, `X_CLIENT_ID`/`SECRET`.

---

### Step 8: Post-Deployment Verification Checklist (Do This Right After Going Live)

1. Open `https://jhatcut.vercel.app` -> register a fresh account.
2. Navigate to `/settings` -> check the **Server Engine Capabilities** card shows:
   - `Database`: `connected (postgresql)`
   - `FFmpeg Renderer`: `Available`
   - `FFprobe Validator`: `Available`
   - `Object Storage`: `S3/R2 Ready`
   - `Queue / Worker`: `Redis Connected`
3. Open `/studio` -> upload a short test `.mp4` -> confirm thumbnail appears, AI transcription completes, and `Open in Editor` -> `Render Clip` produces a downloadable MP4 from R2!

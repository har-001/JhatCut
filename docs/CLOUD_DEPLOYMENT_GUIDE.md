# ClipForge AI (`JhatCut`) — Cloud Deployment Plan & Step-by-Step Guide

> **Tip:** Press `Ctrl+Shift+V` in your editor for rendered Markdown + Mermaid diagrams, or open [cloud-deployment-guide.html](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/docs/cloud-deployment-guide.html) in your browser for visual SVG diagrams, clean tables, and 1-click **Copy** buttons.

---

## 1. Quick Links Directory

### A. Cloud Infrastructure Portals

| Service             | Purpose                                          | Open Portal                                                                |
| ------------------- | ------------------------------------------------ | -------------------------------------------------------------------------- |
| GitHub Repository   | Source code (`main` branch)                      | [github.com/har-001/JhatCut](https://github.com/har-001/JhatCut)           |
| Vercel              | Deploy Next.js Frontend                          | [vercel.com/new](https://vercel.com/new)                                   |
| Render Blueprints   | Deploy API + Worker + Postgres + Redis (1-click) | [dashboard.render.com/blueprints](https://dashboard.render.com/blueprints) |
| Render Dashboard    | Manage deployed services and env variables       | [dashboard.render.com](https://dashboard.render.com)                       |
| Cloudflare R2       | Private video storage bucket & S3 API keys       | [dash.cloudflare.com](https://dash.cloudflare.com)                         |
| Neon *(Alt DB)*     | Free serverless PostgreSQL 16                    | [console.neon.tech](https://console.neon.tech)                             |
| Supabase *(Alt DB)* | Managed PostgreSQL 16                            | [supabase.com/dashboard](https://supabase.com/dashboard)                   |
| Upstash *(Alt)*     | Free serverless Redis queue                      | [console.upstash.com](https://console.upstash.com)                         |
| Railway *(Alt)*     | Alternative Docker + Postgres + Redis hosting    | [railway.app/new](https://railway.app/new)                                 |

### B. Optional AI & Social Developer Portals

| Platform         | Purpose                            | Open Console                                                                  |
| ---------------- | ---------------------------------- | ----------------------------------------------------------------------------- |
| Google AI Studio | Gemini API key (Hinglish ASR / NL) | [aistudio.google.com/apikey](https://aistudio.google.com/apikey)              |
| OpenAI Platform  | Optional Whisper / GPT API key     | [platform.openai.com/api-keys](https://platform.openai.com/api-keys)          |
| Google Cloud     | YouTube Data API v3 + OAuth Client | [console.cloud.google.com](https://console.cloud.google.com/apis/credentials) |
| Meta Developers  | Instagram Reels & Facebook Pages   | [developers.facebook.com](https://developers.facebook.com/apps/)              |
| TikTok Dev       | Content Posting API v2             | [developers.tiktok.com](https://developers.tiktok.com/)                       |
| LinkedIn Dev     | Share on LinkedIn OAuth            | [linkedin.com/developers](https://www.linkedin.com/developers/apps)           |
| X Developer      | X OAuth 2.0 & Media Portal         | [developer.x.com](https://developer.x.com/en/portal/dashboard)                |

### C. Key Repository Files

| File                                                                                                                        | Role                                              |
| --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| [render.yaml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/render.yaml)                         | Render multi-service Blueprint                    |
| [backend/Dockerfile](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/backend/Dockerfile)           | FastAPI + FFmpeg + OpenCV + Whisper image         |
| [Dockerfile.frontend](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/Dockerfile.frontend)         | Self-hosted Next.js container image               |
| [docker-compose.yml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/docker-compose.yml)           | Local / VPS Docker Compose stack                  |
| [.env.example](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/.env.example)                       | Environment variable template                     |
| [generate_secrets.py](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/scripts/generate_secrets.py) | Secret key generator script                       |

---

## 2. Cloud Architecture & Flow Diagrams

### A. System Topology

```mermaid
flowchart TB
    User["Creator Browser"]

    subgraph WebLayer["Frontend Hosting (Vercel)"]
        NextApp["Next.js 15 App + 3D Studio"]
    end

    subgraph ComputeLayer["Backend & Worker (Render / Railway)"]
        FastAPI["FastAPI Web API"]
        Worker["FFmpeg + Whisper + OpenCV Worker"]
    end

    subgraph DataLayer["Managed Cloud Data & Storage"]
        PG["PostgreSQL 16 Database"]
        Redis["Redis Job Queue"]
        R2["Cloudflare R2 Private Bucket"]
    end

    subgraph ExternalAPIs["External APIs (Optional)"]
        AI["Gemini / OpenAI"]
        Social["YouTube / Meta / TikTok / LinkedIn / X"]
    end

    User -->|"1. Open Web UI"| NextApp
    User -->|"2. API + 2MB Upload Chunks"| FastAPI
    User <-->|"3. Presigned HTTPS Video Streams"| R2

    FastAPI -->|"Read / Write State"| PG
    FastAPI -->|"RPUSH Job ID"| Redis
    FastAPI -->|"Upload & Presign"| R2

    Redis -->|"BLPOP Wakeup"| Worker
    PG <-->|"Update Progress & Clips"| Worker
    Worker <-->|"Pull Source / Push Rendered MP4"| R2
    Worker -->|"Transcribe / Refine"| AI
    Worker -->|"Publish Shorts"| Social
```

### B. Setup Order (7 Steps)

```mermaid
flowchart LR
    S1["1. Generate Keys"] --> S2["2. Setup R2 Storage"]
    S2 --> S3["3. Deploy Render Blueprint"]
    S3 --> S4["4. Deploy Vercel App"]
    S4 --> S5["5. Link CORS & URLs"]
    S5 --> S6["6. Verify Settings Page"]
    S6 --> S7["7. Add AI / OAuth Keys"]
```

### C. Cloud Video Upload & Render Flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI API
    participant R as Cloudflare R2
    participant W as Redis + Worker
    participant D as PostgreSQL

    B->>A: Start Upload Session
    A->>D: Create UploadSession
    loop 2MB Chunks
        B->>A: Send Byte Chunk
    end
    B->>A: Complete Upload
    A->>R: Upload Original Video
    A->>D: Save Job (queued)
    A->>W: Push Job ID
    W->>R: Download Temp Copy
    W->>W: Probe + Thumbnail + AI + Render
    W->>R: Upload Thumbnail & MP4
    W->>D: Mark Job Succeeded
    B->>A: Fetch Clip / Media
    A-->>B: Presigned R2 HTTPS URL
```

---

## 3. Cloud Stack & Pricing Plan

| Layer          | Primary Choice    | Alternative        | Free / Starter Tier                | Why Recommended                          |
| -------------- | ----------------- | ------------------ | ---------------------------------- | ---------------------------------------- |
| Frontend       | Vercel Hobby      | Docker VPS         | Free                               | Fast CDN for Next.js 15 + 3D assets      |
| Backend API    | Render Web        | Railway            | Paid starter (~512MB-1GB RAM)      | Runs FastAPI + `ffprobe` without timeout |
| FFmpeg Worker  | Render Worker     | Railway Worker     | Paid starter (~1-2GB RAM)          | Handles Whisper + FFmpeg rendering       |
| Database       | Render Postgres   | Neon / Supabase    | Neon: 0.5 GB Free                  | Managed PostgreSQL 16 + Alembic          |
| Job Queue      | Render Redis      | Upstash Redis      | Upstash: 10,000 cmds/day Free      | Instant background worker dispatch       |
| Video Storage  | Cloudflare R2     | AWS S3             | 10 GB Free + Zero egress fees      | Unlimited bandwidth + HTTPS signed URLs  |

> **Rule:** Never run FastAPI or FFmpeg on Vercel Serverless Functions (no `ffmpeg` binary, short timeouts). Put **only Next.js on Vercel**, and put **FastAPI + Worker on Render or Railway**.

---

## 4. Environment Variables Reference (By Service)

### A. Render `clipforge-backend` & `clipforge-worker` (Set on BOTH)

| Key                      | Value to Enter                                  | Where to Get It                                                  |
| ------------------------ | ----------------------------------------------- | ---------------------------------------------------------------- |
| `ENVIRONMENT`            | `production`                                    | Fixed text                                                       |
| `STORAGE_BACKEND`        | `s3`                                            | Fixed text                                                       |
| `WORKER_INLINE_FALLBACK` | `false`                                         | Fixed text (uses dedicated worker)                               |
| `SECRET_KEY`             | *(Paste from Step 1 script)*                    | Run `scripts/generate_secrets.py`                                |
| `ENCRYPTION_KEY`         | *(Paste from Step 1 script)*                    | Run `scripts/generate_secrets.py`                                |
| `DATABASE_URL`           | *(Auto-linked by Render, or Neon URI)*          | [dashboard.render.com](https://dashboard.render.com)             |
| `REDIS_URL`              | *(Auto-linked by Render, or Upstash URI)*       | [console.upstash.com](https://console.upstash.com)               |
| `S3_ENDPOINT_URL`        | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | [dash.cloudflare.com](https://dash.cloudflare.com)               |
| `S3_BUCKET`              | `clipforge-private-vault`                       | Your Cloudflare R2 bucket name                                   |
| `S3_ACCESS_KEY`          | *(Paste R2 Access Key ID)*                      | Cloudflare R2 -> Manage R2 API Tokens                            |
| `S3_SECRET_KEY`          | *(Paste R2 Secret Access Key)*                  | Cloudflare R2 -> Manage R2 API Tokens                            |
| `S3_REGION`              | `auto`                                          | Fixed text for Cloudflare R2                                     |
| `GEMINI_API_KEY`         | *(Optional)*                                    | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |

### B. Render `clipforge-backend` Only (Add After Step 4)

| Key            | Value to Enter                                | Notes                               |
| -------------- | --------------------------------------------- | ----------------------------------- |
| `FRONTEND_URL` | `https://<your-app>.vercel.app`               | Exact Vercel URL (no trailing `/`)  |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app`               | Comma-separated if custom domain    |
| `BACKEND_URL`  | `https://<your-backend>.onrender.com`         | Your Render Web Service URL         |

### C. Vercel Frontend Project

| Key                    | Value to Enter                                   | Notes                                          |
| ---------------------- | ------------------------------------------------ | ---------------------------------------------- |
| `BACKEND_INTERNAL_URL` | `https://<your-backend>.onrender.com`            | Used by Next.js server proxy (no trailing `/`) |
| `NEXT_PUBLIC_API_URL`  | `https://<your-backend>.onrender.com/api/v1`     | Direct browser calls (avoids 4.5MB limit)      |
| `NEXT_PUBLIC_APP_NAME` | `ClipForge AI`                                   | Or change to `JhatCut`                         |

---

## 5. Step-by-Step Copy-Paste Setup

### Step 1: Generate Security Keys on Your PC

Open PowerShell in `C:\Users\harsh_2pgm3oe\OneDrive\Documents\Coding\Project\JhatCut` and run:

```powershell
.\backend\.venv\Scripts\python.exe scripts\generate_secrets.py
```

Keep the generated `SECRET_KEY` and `ENCRYPTION_KEY` ready. Use the **exact same values** in both Backend and Worker.

---

### Step 2: Create Private Video Vault on Cloudflare R2

1. Open [dash.cloudflare.com](https://dash.cloudflare.com) -> left sidebar **R2 Object Storage** -> **Create bucket**.
2. Enter:
   - **Bucket name:** `clipforge-private-vault`
   - **Public Access:** Keep **OFF**
3. Open bucket **Settings** -> **CORS Policy** -> click **Add CORS policy** and paste:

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

4. Go back to **R2 Overview** -> **Manage R2 API Tokens** -> **Create API Token**:
   - **Token name:** `clipforge-prod-rw`
   - **Permissions:** `Object Read & Write`
   - **Specify bucket:** `clipforge-private-vault`
5. Save `S3_ACCESS_KEY`, `S3_SECRET_KEY`, and `S3_ENDPOINT_URL` (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`).

---

### Step 3: Deploy Backend + Worker + Postgres + Redis on Render

1. Open [dashboard.render.com/blueprints](https://dashboard.render.com/blueprints) -> click **New Blueprint Instance**.
2. Select GitHub repository **`har-001/JhatCut`** (`main` branch).
3. Render reads [render.yaml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/render.yaml) and builds:
   - `clipforge-db` (PostgreSQL)
   - `clipforge-redis` (Redis)
   - `clipforge-backend` (Web API)
   - `clipforge-worker` (Background FFmpeg + AI Worker)
4. Fill all environment keys from **Section 4A** on **both** `clipforge-backend` and `clipforge-worker`.
5. Wait until `clipforge-backend` is **Live**, copy its URL (e.g. `https://clipforge-backend.onrender.com`), and open:
   `https://clipforge-backend.onrender.com/api/v1/health`

#### Alternative: Neon + Upstash + Railway
- **Neon DB:** Create project at [console.neon.tech](https://console.neon.tech) -> copy `DATABASE_URL`.
- **Upstash Redis:** Create DB at [console.upstash.com](https://console.upstash.com) -> copy `REDIS_URL`.
- **Railway Compute:** Open [railway.app/new](https://railway.app/new) -> deploy `har-001/JhatCut` twice using `backend/Dockerfile` (Service 1 = default command, Service 2 = `python -m app.workers.runner`), attach env vars from Section 4A.

---

### Step 4: Deploy Frontend on Vercel

1. Open [vercel.com/new](https://vercel.com/new) -> import **`har-001/JhatCut`**.
2. Keep **Framework Preset** = `Next.js` and **Root Directory** = `./`.
3. Add the 3 variables from **Section 4C** (`BACKEND_INTERNAL_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_APP_NAME`).
4. Click **Deploy** and copy your live Vercel URL (e.g. `https://jhatcut.vercel.app`).

---

### Step 5: Connect Vercel URL to Render & R2 CORS

1. In [dashboard.render.com](https://dashboard.render.com) -> `clipforge-backend` -> **Environment**, update:
   - `FRONTEND_URL` = `https://jhatcut.vercel.app`
   - `CORS_ORIGINS` = `https://jhatcut.vercel.app`
   - `BACKEND_URL` = `https://clipforge-backend.onrender.com`
2. In [dash.cloudflare.com](https://dash.cloudflare.com) -> R2 bucket **Settings** -> **CORS Policy**, replace `https://your-app.vercel.app` with your real `https://jhatcut.vercel.app` URL and save.

---

### Step 6: Google/Facebook User Login & Social Publishing OAuth

#### A. Google & Facebook User Sign-In (One-Click Auth Modal)
Add these optional keys to local `.env` (for local preview) and Render `clipforge-backend` (for cloud):

| Login Provider | Developer Console | Env Variable Names | Notes |
| --- | --- | --- | --- |
| Google Sign-In | [console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials) | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Web OAuth 2.0 Client (`openid email profile`). Falls back to `YOUTUBE_CLIENT_ID`/`SECRET` if reused. |
| Facebook Login | [developers.facebook.com/apps](https://developers.facebook.com/apps/) | `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET` | Add **Facebook Login** product (`email, public_profile`). Falls back to `META_APP_ID`/`SECRET` if reused. |

Copy-paste these exact **Authorized Redirect URIs** into Google Cloud Console & Meta App Dashboard:

```text
Google Local:     http://127.0.0.1:3001/auth/callback?provider=google
Facebook Local:   http://127.0.0.1:3001/auth/callback?provider=facebook
Google Prod:      https://jhatcut.vercel.app/auth/callback?provider=google
Facebook Prod:    https://jhatcut.vercel.app/auth/callback?provider=facebook
```

#### B. AI & Social Publishing Channels
Add these keys in Render (`clipforge-backend` **and** `clipforge-worker`) only when activating those platforms:

| Platform | Developer Console | Env Variable Names |
| --- | --- | --- |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `GEMINI_API_KEY` |
| YouTube Shorts | [console.cloud.google.com](https://console.cloud.google.com/apis/credentials) | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` |
| Instagram Reels | [developers.facebook.com](https://developers.facebook.com/apps/) | `META_APP_ID`, `META_APP_SECRET` |
| Facebook Pages | [developers.facebook.com](https://developers.facebook.com/apps/) | `META_APP_ID`, `META_APP_SECRET` |
| TikTok | [developers.tiktok.com](https://developers.tiktok.com/) | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` |
| LinkedIn | [linkedin.com/developers](https://www.linkedin.com/developers/apps) | `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET` |
| X (Twitter) | [developer.x.com](https://developer.x.com/en/portal/dashboard) | `X_CLIENT_ID`, `X_CLIENT_SECRET` |

#### C. Social Publishing Redirect URIs (Copy-Paste Into Developer Consoles)
Replace `jhatcut.vercel.app` with your actual Vercel domain:

```text
YouTube:   https://jhatcut.vercel.app/social/callback?platform=youtube
Instagram: https://jhatcut.vercel.app/social/callback?platform=instagram
Facebook:  https://jhatcut.vercel.app/social/callback?platform=facebook
TikTok:    https://jhatcut.vercel.app/social/callback?platform=tiktok
LinkedIn:  https://jhatcut.vercel.app/social/callback?platform=linkedin
X:         https://jhatcut.vercel.app/social/callback?platform=x
```

---

## 6. Post-Launch Verification & Quick Fixes

### Live Check After Deploy
1. Open your Vercel site -> sign up -> go to `/settings`.
2. Confirm **Server Engine Capabilities** shows:
   - `Database`: `connected (postgresql)`
   - `Object Storage`: `S3/R2 Ready`
   - `Queue / Worker`: `Redis Connected`
   - `FFmpeg Renderer` & `FFprobe Validator`: `Available`
3. Upload a short `.mp4` in `/studio` -> run AI analysis -> open in `/editor` -> click **Render Clip** -> download verified MP4.

### Troubleshooting

| Problem                         | Cause                                    | Exact Fix                                                          |
| ------------------------------- | ---------------------------------------- | ------------------------------------------------------------------ |
| Video preview won't play        | R2 CORS missing your Vercel domain       | Add exact `https://...vercel.app` to R2 CORS `AllowedOrigins`      |
| Jobs stay `queued`              | Worker down or mismatched keys           | Confirm `clipforge-worker` is running with matching `SECRET_KEY`   |
| Login / API fails with CORS     | `CORS_ORIGINS` missing Vercel URL        | Update `FRONTEND_URL` & `CORS_ORIGINS` on Render Backend           |
| Social shows `Config Required`  | OAuth client ID/secret missing in Render | Add keys from Step 6 to both Backend and Worker and redeploy       |

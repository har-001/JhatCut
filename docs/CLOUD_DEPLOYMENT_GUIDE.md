# ClipForge AI (`JhatCut`) — Master Cloud Deployment Plan & Step-by-Step Guide

> Complete cloud setup manual with every direct dashboard link, clean architecture & flow diagrams, copy-paste environment variables, CORS JSON, OAuth callback URLs, and post-launch verification.

---

## 1. Quick Links Directory (Every Portal & Repo File You Need)

### Cloud Infrastructure Portals
| Service | Purpose | Direct Link |
|---|---|---|
| **GitHub Repo** | Source code (`main` branch) | https://github.com/har-001/JhatCut |
| **Vercel** | Deploy Next.js Frontend | https://vercel.com/new |
| **Render Dashboard** | Deploy Backend, Worker, Postgres & Redis via `render.yaml` | https://dashboard.render.com |
| **Render Blueprints** | One-click Blueprint deploy page | https://dashboard.render.com/blueprints |
| **Railway** *(Alt)* | Alternative Docker + Postgres + Redis host | https://railway.app/new |
| **Cloudflare Dashboard** | Create private R2 Video Bucket & API keys | https://dash.cloudflare.com |
| **Neon Console** *(Alt DB)* | Serverless PostgreSQL 16 (Free tier) | https://console.neon.tech |
| **Supabase** *(Alt DB)* | Managed PostgreSQL 16 (Free tier) | https://supabase.com/dashboard |
| **Upstash Console** *(Alt Redis)* | Serverless Redis queue (Free tier) | https://console.upstash.com |

### AI & Social Developer Consoles (Optional Integrations)
| Provider | Purpose | Direct Link |
|---|---|---|
| **Google AI Studio** | `GEMINI_API_KEY` (Hinglish/Hindi ASR & NL edits) | https://aistudio.google.com/apikey |
| **OpenAI Platform** | `OPENAI_API_KEY` (Optional Whisper / LLM) | https://platform.openai.com/api-keys |
| **Google Cloud Console** | YouTube Data API v3 & OAuth 2.0 Credentials | https://console.cloud.google.com/apis/credentials |
| **Meta for Developers** | Instagram Reels & Facebook Pages App | https://developers.facebook.com/apps/ |
| **TikTok for Developers** | Content Posting API v2 App | https://developers.tiktok.com/ |
| **LinkedIn Developers** | OAuth 2.0 & Share on LinkedIn App | https://www.linkedin.com/developers/apps |
| **X Developer Portal** | X OAuth 2.0 & Media API App | https://developer.x.com/en/portal/dashboard |

### Key Files in This Repository
| File | Role |
|---|---|
| [render.yaml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/render.yaml) | Multi-service Render Blueprint (Web API + Worker + Postgres + Redis) |
| [backend/Dockerfile](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/backend/Dockerfile) | Docker image with Python 3.12, `ffmpeg`, `ffprobe`, OpenCV & Faster-Whisper |
| [Dockerfile.frontend](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/Dockerfile.frontend) | Docker image for Next.js frontend (if self-hosting) |
| [docker-compose.yml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/docker-compose.yml) | Full local/VPS container stack |
| [.env.example](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/.env.example) | Complete environment template |
| [scripts/generate_secrets.py](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/scripts/generate_secrets.py) | Generates `SECRET_KEY` and `ENCRYPTION_KEY` |

---

## 2. Cloud Architecture & Data Flow Diagrams

### A. System Topology (How Every Cloud Service Connects)

```mermaid
flowchart TB
    User["Creator Browser"]
    Vercel["Vercel - Next.js 15 Frontend"]
    Backend["Render Web - FastAPI API"]
    Worker["Render Worker - FFmpeg + Whisper + OpenCV"]
    Postgres["Managed PostgreSQL 16"]
    Redis["Managed Redis Queue"]
    R2["Cloudflare R2 Private Bucket"]
    AI["Gemini / OpenAI APIs (Optional)"]
    Social["YouTube / Meta / TikTok / LinkedIn / X"]

    User -->|"HTTPS Pages & 3D Studio"| Vercel
    User -->|"API Calls & 2MB Upload Chunks"| Backend
    User <-->|"Presigned HTTPS Video & MP4 Streams"| R2

    Backend -->|"SQLAlchemy / Alembic"| Postgres
    Backend -->|"Enqueue Job ID"| Redis
    Backend -->|"Upload / Presign Objects"| R2

    Redis -->|"Wakeup BLPOP"| Worker
    Postgres <-->|"Job State, Transcripts, Clips"| Worker
    Worker <-->|"Download Source / Upload Renders"| R2
    Worker -->|"Optional Transcription / Copy"| AI
    Worker -->|"OAuth Encrypted Publish"| Social
```

### B. Deployment Execution Order (Step Sequence)

```mermaid
flowchart LR
    S1["1. Generate Keys"] --> S2["2. Setup Cloudflare R2"]
    S2 --> S3["3. Deploy Render Blueprint (DB + Redis + API + Worker)"]
    S3 --> S4["4. Deploy Vercel Frontend"]
    S4 --> S5["5. Update CORS & FRONTEND_URL"]
    S5 --> S6["6. Verify /settings Diagnostics"]
    S6 --> S7["7. Optional AI & OAuth Keys"]
```

### C. End-to-End Video Pipeline in the Cloud

```mermaid
sequenceDiagram
    participant U as Browser UI
    participant API as FastAPI Backend
    participant R2 as Cloudflare R2
    participant Q as Redis + Worker
    participant DB as PostgreSQL

    U->>API: POST /media/projects/{id}/upload-sessions
    API->>DB: Save UploadSession
    loop 2MB Chunks
        U->>API: PUT /upload-sessions/{id}/chunk
    end
    U->>API: POST /upload-sessions/{id}/complete
    API->>R2: Upload Original MP4
    API->>DB: Create Job (status=queued)
    API->>Q: RPUSH clipforge:jobs
    Q->>R2: Download Temp Copy
    Q->>Q: Run ffprobe + Thumbnail + Proxy
    Q->>R2: Upload Thumbnail & Proxy
    Q->>DB: Save MediaProbe & Job succeeded
    U->>API: GET /media/{id}
    API-->>U: Return Presigned R2 HTTPS URLs
```

---

## 3. Master Cloud Stack & Cost Comparison Table

| Layer | Recommended Option | Alternative Option | Free / Starter Allowance | Why This Setup |
|---|---|---|---|---|
| **Frontend** | Vercel Hobby | Render / Docker VPS | Free | Zero-config Next.js 15 CDN + SSL |
| **Backend API** | Render Docker Web | Railway Service | Paid starter recommended (~512MB–1GB RAM) | Runs FastAPI + `ffprobe` validation |
| **FFmpeg/AI Worker** | Render Background Worker | Railway Worker | Paid starter (~1–2GB RAM for Whisper + FFmpeg) | Prevents web timeouts during video rendering |
| **PostgreSQL DB** | Render Postgres (`render.yaml`) | Neon (`neon.tech`) / Supabase | Neon: 0.5 GB Free / Render: Starter | Relational data, Alembic migrations, job locks |
| **Redis Queue** | Render Key Value (`render.yaml`) | Upstash Redis (`upstash.com`) | Upstash: 10k cmds/day Free | Instant worker wakeup + rate-limit ready |
| **Video Storage** | Cloudflare R2 | AWS S3 / Supabase S3 | R2: 10 GB/month Free + **\$0 egress** | Zero bandwidth charges for video playback/downloads |

> **Critical Architecture Rule:** Do **not** host the Python FastAPI backend or FFmpeg worker on Vercel Serverless Functions. Vercel lacks `ffmpeg` binaries and enforces short request timeouts. Keep **only the Next.js frontend on Vercel**, and keep **FastAPI + Worker on Render or Railway**.

---

## 4. Complete Environment Variables Master Table

Copy-paste exact variable names from this table into each platform.

| Env Variable | Where to Set | Exact Value / Format | Notes |
|---|---|---|---|
| `ENVIRONMENT` | Render Backend + Worker | `production` | Enforces strong `SECRET_KEY` and strict security |
| `STORAGE_BACKEND` | Render Backend + Worker | `s3` | Activates Cloudflare R2 / S3 storage |
| `WORKER_INLINE_FALLBACK` | Render Backend + Worker | `false` | Forces heavy jobs onto dedicated worker |
| `SECRET_KEY` | Render Backend + Worker | *(output of `generate_secrets.py`)* | Must be identical on Backend and Worker |
| `ENCRYPTION_KEY` | Render Backend + Worker | *(output of `generate_secrets.py`)* | Fernet key encrypting OAuth tokens; identical on both |
| `DATABASE_URL` | Render Backend + Worker | *(auto-injected by `render.yaml` or Neon URI)* | `postgres://` & `postgresql://` auto-normalized |
| `REDIS_URL` | Render Backend + Worker | *(auto-injected by `render.yaml` or Upstash URI)* | Enables instant Redis wakeup |
| `S3_ENDPOINT_URL` | Render Backend + Worker | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | From Cloudflare R2 overview |
| `S3_BUCKET` | Render Backend + Worker | `clipforge-private-vault` | Your private R2 bucket name |
| `S3_ACCESS_KEY` | Render Backend + Worker | *(R2 Access Key ID)* | From R2 API token screen |
| `S3_SECRET_KEY` | Render Backend + Worker | *(R2 Secret Access Key)* | From R2 API token screen |
| `S3_REGION` | Render Backend + Worker | `auto` | Required `auto` for Cloudflare R2 |
| `FRONTEND_URL` | Render Backend | `https://<your-app>.vercel.app` | Used for OAuth redirects & CORS |
| `BACKEND_URL` | Render Backend | `https://<your-backend>.onrender.com` | Public API URL |
| `CORS_ORIGINS` | Render Backend | `https://<your-app>.vercel.app` | Comma-separated if multiple domains |
| `BACKEND_INTERNAL_URL` | **Vercel Frontend** | `https://<your-backend>.onrender.com` | No trailing slash! Used by `/api/v1/[...path]` proxy |
| `NEXT_PUBLIC_API_URL` | **Vercel Frontend** | `https://<your-backend>.onrender.com/api/v1` | Direct browser-to-backend calls (bypasses Vercel 4.5MB upload limit) |
| `NEXT_PUBLIC_APP_NAME` | **Vercel Frontend** | `ClipForge AI` | Change to `JhatCut` if preferred |
| `GEMINI_API_KEY` | Render Backend + Worker *(Opt)* | *(key from Google AI Studio)* | Optional upgraded ASR & NL editing |

---

## 5. Step-by-Step Manual Setup Instructions

### Step 1: Generate Your Secret Keys (Local PowerShell)

1. Open PowerShell inside `C:\Users\harsh_2pgm3oe\OneDrive\Documents\Coding\Project\JhatCut`.
2. Run:
   ```powershell
   .\backend\.venv\Scripts\python.exe scripts\generate_secrets.py
   ```
3. Keep the printed `SECRET_KEY=...` and `ENCRYPTION_KEY=...` open. Never commit them to GitHub.

---

### Step 2: Create Your Private Video Vault on Cloudflare R2

1. Open https://dash.cloudflare.com -> Sign in -> Click **R2 Object Storage** in the left sidebar.
2. Click **Create bucket**:
   - **Bucket name:** `clipforge-private-vault`
   - **Location:** `Automatic` (or `APAC`)
   - Leave **Public Access** disabled (private bucket).
3. Open your new bucket -> click **Settings** tab -> scroll to **CORS Policy** -> click **Add CORS policy** -> paste:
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
4. Return to **R2 Object Storage** overview -> right sidebar click **Manage R2 API Tokens** -> **Create API Token**:
   - **Token name:** `clipforge-prod-rw`
   - **Permissions:** `Object Read & Write`
   - **Specify bucket:** `clipforge-private-vault`
5. Copy **Access Key ID** (`S3_ACCESS_KEY`), **Secret Access Key** (`S3_SECRET_KEY`), and the **S3 Jurisdiction Endpoint** (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`).

---

### Step 3: Deploy Database, Redis, Backend API & FFmpeg Worker on Render

1. Open https://dashboard.render.com/blueprints -> click **New Blueprint Instance**.
2. Connect GitHub and select `har-001/JhatCut` (branch `main`).
3. Render automatically reads [render.yaml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/render.yaml) and provisions:
   - `clipforge-db` (PostgreSQL)
   - `clipforge-redis` (Redis)
   - `clipforge-backend` (Web API)
   - `clipforge-worker` (Dedicated FFmpeg + AI Worker)
4. When prompted for environment variables, fill every `sync: false` key on **both** `clipforge-backend` and `clipforge-worker` using Section 4 above.
   *(Tip: Copy the auto-generated `SECRET_KEY` from `clipforge-backend` or paste your Step 1 `SECRET_KEY` into both services so signed tokens and worker encryption match.)*
5. Click **Approve** / **Apply**. Wait until `clipforge-backend` shows **Live**.
6. Copy your live backend URL (example: `https://clipforge-backend.onrender.com`) and verify it in your browser:
   `https://clipforge-backend.onrender.com/api/v1/health`

#### Alternative Path (If Using Neon + Upstash + Railway Instead of Render)
- **Database:** Create a project at https://console.neon.tech -> copy the `postgresql://...` connection string into `DATABASE_URL`.
- **Redis:** Create a Redis database at https://console.upstash.com -> copy `rediss://...` into `REDIS_URL`.
- **Compute:** Open https://railway.app/new -> Deploy from GitHub `har-001/JhatCut` twice using `backend/Dockerfile`:
  - Service 1 (`backend`): keep default `Dockerfile` CMD.
  - Service 2 (`worker`): override Start Command to `python -m app.workers.runner`.
  - Paste all variables from Section 4 into both services.

---

### Step 4: Deploy Frontend on Vercel

1. Open https://vercel.com/new -> click **Import** next to `har-001/JhatCut`.
2. Leave **Framework Preset** as `Next.js` and **Root Directory** as `./`.
3. Open **Environment Variables** and add these 3 exact entries:
   - `BACKEND_INTERNAL_URL` = `https://clipforge-backend.onrender.com` *(your Step 3 backend URL, no trailing slash)*
   - `NEXT_PUBLIC_API_URL` = `https://clipforge-backend.onrender.com/api/v1`
   - `NEXT_PUBLIC_APP_NAME` = `ClipForge AI`
4. Click **Deploy**.
5. Copy your live Vercel domain (example: `https://jhatcut.vercel.app`).

---

### Step 5: Connect Vercel, Render & R2 CORS Together

1. **Render -> `clipforge-backend` -> Environment:**
   - Set `FRONTEND_URL` = `https://jhatcut.vercel.app`
   - Set `CORS_ORIGINS` = `https://jhatcut.vercel.app`
   - Set `BACKEND_URL` = `https://clipforge-backend.onrender.com`
   - Click **Save Changes** (restarts backend automatically).
2. **Cloudflare R2 -> `clipforge-private-vault` -> Settings -> CORS Policy:**
   - Replace `https://your-app.vercel.app` with `https://jhatcut.vercel.app` and click **Save**.

---

### Step 6: Optional — Activate AI & Social Platform OAuth

Paste these keys into **both** Render `clipforge-backend` and `clipforge-worker` Environment tabs whenever you are ready:

| Platform | Portal Link | Exact Redirect URI to Add in Console | Env Keys to Add on Render |
|---|---|---|---|
| **Google Gemini AI** | https://aistudio.google.com/apikey | *(None)* | `GEMINI_API_KEY` |
| **YouTube Shorts** | https://console.cloud.google.com/apis/credentials | `https://jhatcut.vercel.app/social/callback?platform=youtube` | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` |
| **Instagram Reels** | https://developers.facebook.com/apps/ | `https://jhatcut.vercel.app/social/callback?platform=instagram` | `META_APP_ID`, `META_APP_SECRET` |
| **Facebook Pages** | https://developers.facebook.com/apps/ | `https://jhatcut.vercel.app/social/callback?platform=facebook` | `META_APP_ID`, `META_APP_SECRET` |
| **TikTok** | https://developers.tiktok.com/ | `https://jhatcut.vercel.app/social/callback?platform=tiktok` | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` |
| **LinkedIn** | https://www.linkedin.com/developers/apps | `https://jhatcut.vercel.app/social/callback?platform=linkedin` | `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET` |
| **X (Twitter)** | https://developer.x.com/en/portal/dashboard | `https://jhatcut.vercel.app/social/callback?platform=x` | `X_CLIENT_ID`, `X_CLIENT_SECRET` |

---

## 6. Post-Launch Verification & Troubleshooting

### Live Verification Checklist
1. Open `https://jhatcut.vercel.app` and create your first user account.
2. Open `https://jhatcut.vercel.app/settings` and verify **Server Engine Capabilities** shows:
   - `Database`: `connected (postgresql)`
   - `Object Storage`: `S3/R2 Ready`
   - `Queue / Worker`: `Redis Connected`
   - `FFmpeg Renderer` & `FFprobe Validator`: `Available`
3. Open `/studio` -> upload a test `.mp4` -> verify thumbnail loads from R2 -> run AI analysis -> open in `/editor` -> click **Render Clip** -> verify downloadable MP4 export.

### Quick Troubleshooting Table
| Symptom | Likely Cause | Fix |
|---|---|---|
| Video uploads ok, but `<video>` preview shows blank/error | Missing Cloudflare R2 CORS policy for your Vercel domain | Add exact `https://...vercel.app` origin to R2 CORS Policy (`GET`, `HEAD`, `Range` header) |
| Jobs stay `queued` forever | Worker service is down or `SECRET_KEY` differs | Ensure `clipforge-worker` is running `python -m app.workers.runner` on same `DATABASE_URL` & `REDIS_URL` |
| Login / API fails with CORS error in browser | `CORS_ORIGINS` doesn't include Vercel URL | Set `FRONTEND_URL` and `CORS_ORIGINS` on Render Backend to `https://<your-app>.vercel.app` |
| OAuth connect button disabled (`Config Required`) | Platform client ID/secret not set in Render env | Add platform keys from Step 6 and redeploy backend + worker |

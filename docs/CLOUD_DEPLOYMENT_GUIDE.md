# ClipForge AI (`JhatCut`) — Free Cloud Deployment Plan & Step-by-Step Guide

> **Stack Selected:** **Vercel (Frontend)** + **Render Free (Backend + Embedded Worker)** + **Supabase (PostgreSQL 16)** + **Cloudflare R2 (Private Video Vault)** + **Google Gemini Free Tier (Hinglish AI)**  
> **Tip:** Open [cloud-deployment-guide.html](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/docs/cloud-deployment-guide.html) in a browser for interactive **Copy** buttons and SVG diagrams, or share [ClipForge_Cloud_Deployment_Guide.pdf](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/docs/ClipForge_Cloud_Deployment_Guide.pdf).

---

## 1. Quick Links Directory

### A. Primary Free Cloud Portals

| Layer | Service | Why Chosen | Open Portal |
| --- | --- | --- | --- |
| Source Repo | GitHub (`har-001/JhatCut`) | Auto-deploy on `main` | [github.com/har-001/JhatCut](https://github.com/har-001/JhatCut) |
| Frontend | Vercel (Hobby Free) | Fastest Next.js 15 edge CDN ($0/mo) | [vercel.com/new](https://vercel.com/new) |
| Backend + AI/FFmpeg | Render Blueprint (`render.yaml`) | Free Web Docker container ($0/mo, no card) | [dashboard.render.com/blueprints](https://dashboard.render.com/blueprints) |
| Faster Free Alt Backend | Hugging Face Spaces (Docker) | **16 GB RAM, 2 vCPU, No Card** (32x Render Free RAM) | [huggingface.co/new-space](https://huggingface.co/new-space) |
| PostgreSQL DB | Supabase Free | **500 MB DB, never expires in 30d**, free IPv4 Session Pooler | [supabase.com/dashboard](https://supabase.com/dashboard) |
| Video Vault (Storage) | Cloudflare R2 | **10 GB forever free + $0 egress fees** (beats AWS S3) | [dash.cloudflare.com](https://dash.cloudflare.com) |
| Keep-Alive Ping *(Opt)* | UptimeRobot Free | Pings `/api/v1/health` every 5m to prevent sleep | [uptimerobot.com](https://uptimerobot.com) |
| Free AI Keys *(Opt)* | Google AI Studio (`GEMINI_API_KEY`) | Saves RAM on Render Free + fast Hinglish ASR | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |

### B. Speed & Free-Tier Honest Comparison (Why This Combination Wins)

| Layer | Recommended Free Setup | Alternative Tested | Why Recommended / Free Caveat |
| --- | --- | --- | --- |
| **Frontend** | **Vercel Free Hobby** | Cloudflare Pages / Docker | Best native support for Next.js 15 App Router SSR & `/api/v1` proxy |
| **Database** | **Supabase Free (500 MB)** | Render Postgres Free | Render Postgres Free deletes DB after 30 days; Supabase lasts indefinitely (pauses only after 7d idle; use **Session Pooler `:5432`** for IPv4!) |
| **Storage** | **Cloudflare R2 (10 GB)** | AWS S3 / Supabase S3 | **Cloudflare R2 beats AWS S3:** 10 GB **Forever Free + $0 egress bandwidth**, whereas AWS S3 Free is 5 GB for 12 months only + paid egress! *(No card? Use Supabase Storage S3: 1 GB free)* |
| **Backend** | **Render Free Web** (`512 MB`) | Hugging Face Spaces / Koyeb | Render Free works with $0 & no card via `render.yaml` (`WORKER_INLINE_FALLBACK=true`), but sleeps after 15m idle (~60s wake) & has 512 MB RAM. **Want 32x RAM + faster FFmpeg/Whisper for $0?** Deploy `backend/Dockerfile` on **Hugging Face Spaces Docker Free (16 GB RAM, 2 vCPU, no card)**! |
| **AI ASR** | **Gemini Free (`GEMINI_API_KEY`)** | Local `faster-whisper` | Gemini runs Hinglish/Hindi ASR in the cloud with ~0 MB local RAM so Render Free (`512 MB`) won't OOM-crash. |

> **Important Serverless Rule:** Never run FastAPI or FFmpeg inside Vercel Serverless Functions (no `ffmpeg` binary and strict request limits). Put **only Next.js on Vercel**, and put **FastAPI + FFmpeg + AI on Render Free (or Hugging Face Docker)**.

---

## 2. Cloud Architecture & Flow Diagrams

### A. Free-Tier Production Topology (Vercel + Render Free + Supabase + Cloudflare R2)

```mermaid
flowchart TB
    User["Creator Browser"]

    subgraph WebLayer["Frontend (Vercel Free)"]
        NextApp["Next.js 15 App + 3D Studio"]
    end

    subgraph ComputeLayer["Backend + Embedded Worker (Render Free / HF Docker)"]
        FastAPI["FastAPI Web API + Auth + Presign"]
        Worker["In-Process Async Pool (FFmpeg + OpenCV + Scheduler)"]
    end

    subgraph DataLayer["Managed Data & Storage (Free Tiers)"]
        Supa["Supabase PostgreSQL 16 (IPv4 Session Pooler :5432)"]
        R2["Cloudflare R2 Private Bucket (10 GB Free + $0 Egress)"]
    end

    subgraph ExternalAPIs["Free Cloud AI & OAuth"]
        AI["Google Gemini Free API (Hinglish ASR / EDL)"]
        AuthSocial["Google / Facebook Sign-In & Social Publish"]
    end

    User -->|"1. Open Web UI"| NextApp
    User -->|"2. Direct API + 2MB Chunks"| FastAPI
    User <-->|"3. Direct Presigned HTTPS Video Streams"| R2

    FastAPI -->|"Pool Read/Write (:5432 SSL)"| Supa
    FastAPI -->|"Upload & Presign"| R2
    FastAPI -->|"Dispatch 1-Worker Thread"| Worker
    Worker <-->|"Pull Source / Push Rendered MP4"| R2
    Worker <-->|"Update Job Progress & Clips"| Supa
    Worker -->|"Low-RAM Cloud ASR"| AI
    FastAPI -->|"OAuth 2.0"| AuthSocial
```

---

## 3. Environment Variables Reference

### A. Render `clipforge-backend` (Free Blueprint `render.yaml`)

| Key | Value to Enter | Where to Get It |
| --- | --- | --- |
| `ENVIRONMENT` | `production` | Auto-set by `render.yaml` |
| `WORKER_INLINE_FALLBACK` | `true` | Auto-set (`render.yaml`) — runs async jobs inside Web Service |
| `WORKER_MAX_CONCURRENCY` | `1` | Auto-set (`render.yaml`) — protects Render Free `512 MB` RAM |
| `STORAGE_BACKEND` | `s3` | Auto-set by `render.yaml` |
| `S3_REGION` | `auto` | Auto-set for Cloudflare R2 |
| `SECRET_KEY` | *(Auto-generated by Render)* | `generateValue: true` in `render.yaml` |
| `ENCRYPTION_KEY` | *(Paste from Step 1)* | Run `scripts/generate_secrets.py` |
| `DATABASE_URL` | `postgresql://postgres.<REF>:<PASS>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require` | **Supabase** -> Connect -> **Session Pooler (port 5432)** |
| `S3_ENDPOINT_URL` | `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` | **Cloudflare R2** Overview *(or Supabase Storage S3 URL)* |
| `S3_BUCKET` | `clipforge-private-vault` | Cloudflare R2 / Supabase Bucket Name |
| `S3_ACCESS_KEY` | *(R2 Access Key ID)* | Cloudflare R2 -> Manage R2 API Tokens |
| `S3_SECRET_KEY` | *(R2 Secret Access Key)* | Cloudflare R2 -> Manage R2 API Tokens |
| `GEMINI_API_KEY` | *(Recommended Free API key)* | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| `FRONTEND_URL` | `https://<your-app>.vercel.app` | Update right after Step 5 Vercel deploy |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app` | Exact Vercel URL (comma-separated if custom domain) |
| `BACKEND_URL` | `https://<your-backend>.onrender.com` | Your live Render URL |

### B. Vercel Frontend Project

| Key | Value to Enter | Notes |
| --- | --- | --- |
| `BACKEND_INTERNAL_URL` | `https://<your-backend>.onrender.com` | Used by `/api/v1/*` Next.js proxy (no trailing `/`) |
| `NEXT_PUBLIC_API_URL` | `https://<your-backend>.onrender.com/api/v1` | Direct browser-to-Render uploads (avoids Vercel 4.5 MB cap) |
| `NEXT_PUBLIC_APP_NAME` | `ClipForge AI` | Display name (or `JhatCut`) |

---

## 4. Step-by-Step Copy-Paste Setup Guide

### Step 1: Generate Encryption Key Locally

Run in PowerShell inside `C:\Users\harsh_2pgm3oe\OneDrive\Documents\Coding\Project\JhatCut`:

```powershell
.\backend\.venv\Scripts\python.exe scripts\generate_secrets.py
```

Copy the printed `ENCRYPTION_KEY` (Render auto-generates `SECRET_KEY` for you).

---

### Step 2: Create Free PostgreSQL Database on Supabase (IPv4 Pooler)

1. Open [supabase.com/dashboard](https://supabase.com/dashboard) -> **New project** -> choose the region closest to you (e.g. Mumbai `ap-south-1` or Singapore `ap-southeast-1`) -> set a strong DB password and save it.
2. Wait ~2 minutes for provisioning, then click the top **Connect** button.
3. Under **Connection String**:
   - Switch **Method** to **Session Pooler** (port **`5432`**, NOT Direct IPv6 host and NOT `:6543`!).
   - Copy the URI — it looks like:
     ```text
     postgresql://postgres.<PROJECT_REF>:<YOUR-PASSWORD>@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
     ```
   - *(Why Session Pooler? Supabase Free direct host `db.*.supabase.co` is IPv6-only and unreachable from Render Free IPv4 containers. ClipForge's `config.py` also auto-adds `?sslmode=require` and `+psycopg2` automatically!)*

---

### Step 3: Create Free Video Vault on Cloudflare R2 (`10 GB + $0 Egress`)

1. Open [dash.cloudflare.com](https://dash.cloudflare.com) -> **R2 Object Storage** -> **Create bucket** -> Name: `clipforge-private-vault` (**Public Access OFF**).
2. Bucket **Settings** -> **CORS Policy** -> **Add CORS policy** and paste:

```json
[
  {
    "AllowedOrigins": [
      "http://localhost:3001",
      "https://your-app.vercel.app"
    ],
    "AllowedMethods": ["GET", "HEAD"],
    "AllowedHeaders": ["Range", "Content-Type"],
    "ExposeHeaders": ["Content-Range", "Content-Length", "Accept-Ranges"],
    "MaxAgeSeconds": 3600
  }
]
```

3. Go to **R2 Overview** -> **Manage R2 API Tokens** -> **Create API Token** (`Object Read & Write`, scoped to `clipforge-private-vault`).
4. Copy `S3_ACCESS_KEY`, `S3_SECRET_KEY`, and `S3_ENDPOINT_URL` (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`).
5. **No card for R2 right now?** You can temporarily use **Supabase Storage S3** (`1 GB Free`, no card): in Supabase Project Settings -> **Storage** -> **S3 Access Keys**, create a private bucket `clipforge-private-vault` and use endpoint `https://<PROJECT_REF>.supabase.co/storage/v1/s3` + `S3_REGION=<region>`. Our `storage.py` automatically uses path-style addressing for both!

---

### Step 4: Deploy Free Backend on Render (`render.yaml`) *(or Fast 16 GB Free Alt on Hugging Face)*

1. First get a free `GEMINI_API_KEY` at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) so transcription & highlights use almost 0 RAM on Render Free.
2. Open [dashboard.render.com/blueprints](https://dashboard.render.com/blueprints) -> **New Blueprint Instance** -> pick **`har-001/JhatCut`** (`main` branch).
3. Render reads the updated free-tier [render.yaml](file:///c:/Users/harsh_2pgm3oe/OneDrive/Documents/Coding/Project/JhatCut/render.yaml) (`plan: free` Web Service + embedded async worker — **$0/mo**!).
4. Paste: `ENCRYPTION_KEY`, `DATABASE_URL` (Supabase Session Pooler URI from Step 2), `S3_ENDPOINT_URL`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `GEMINI_API_KEY`, and temporary `FRONTEND_URL=https://placeholder.vercel.app`, `CORS_ORIGINS=https://placeholder.vercel.app`.
5. Wait for build + live deploy -> copy your Render URL (e.g. `https://clipforge-backend.onrender.com`) and verify `/api/v1/health`.

> **Want MUCH faster free video rendering without 15m sleep/512 MB limits?**  
> On [huggingface.co/new-space](https://huggingface.co/new-space), create a **Free Docker Space** (**16 GB RAM, 2 vCPU, No Credit Card**) linked to `har-001/JhatCut` pointing to `backend/Dockerfile` (`WORKER_MAX_CONCURRENCY=2`), using the exact same Supabase `DATABASE_URL` and Cloudflare R2 `S3_*` variables!

---

### Step 5: Deploy Next.js Frontend on Vercel

1. Open [vercel.com/new](https://vercel.com/new) -> import **`har-001/JhatCut`** (`Root Directory: ./`, Framework: `Next.js`).
2. Add the 3 Environment Variables:
   - `BACKEND_INTERNAL_URL` = `https://clipforge-backend.onrender.com`
   - `NEXT_PUBLIC_API_URL` = `https://clipforge-backend.onrender.com/api/v1`
   - `NEXT_PUBLIC_APP_NAME` = `ClipForge AI`
3. Click **Deploy** and copy your live Vercel URL (e.g. `https://jhatcut.vercel.app`).

---

### Step 6: Wire Live Domains, Keep-Alive Ping & Google/Facebook Login

1. **Render `clipforge-backend` -> Environment**, update to your real URLs and Save & Deploy:
   - `FRONTEND_URL` = `https://jhatcut.vercel.app`
   - `CORS_ORIGINS` = `https://jhatcut.vercel.app`
   - `BACKEND_URL` = `https://clipforge-backend.onrender.com`
2. **Cloudflare R2 -> `clipforge-private-vault` -> CORS Policy**, replace `https://your-app.vercel.app` with your real `https://jhatcut.vercel.app`.
3. **Optional Free Speed Boost (Avoid 60s Render Cold Wake):** At [uptimerobot.com](https://uptimerobot.com), create a free 5-minute HTTP monitor on `https://clipforge-backend.onrender.com/api/v1/health` so Render stays warm and Supabase stays active.
4. **Google & Facebook Sign-In Env Keys + Redirect URIs:**
   Add `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET` on Render `clipforge-backend`, and whitelist:

```text
Google Local:     http://127.0.0.1:3001/auth/callback?provider=google
Facebook Local:   http://127.0.0.1:3001/auth/callback?provider=facebook
Google Prod:      https://jhatcut.vercel.app/auth/callback?provider=google
Facebook Prod:    https://jhatcut.vercel.app/auth/callback?provider=facebook
```

5. **Optional Social Publishing Redirect URIs:**

```text
YouTube:   https://jhatcut.vercel.app/social/callback?platform=youtube
Instagram: https://jhatcut.vercel.app/social/callback?platform=instagram
Facebook:  https://jhatcut.vercel.app/social/callback?platform=facebook
TikTok:    https://jhatcut.vercel.app/social/callback?platform=tiktok
LinkedIn:  https://jhatcut.vercel.app/social/callback?platform=linkedin
X:         https://jhatcut.vercel.app/social/callback?platform=x
```

---

## 5. Post-Launch Verification & Quick Fixes

1. Open `https://jhatcut.vercel.app` -> Sign Up (or Google/Facebook login) -> go to `/settings`.
2. Verify **Server Engine Capabilities**: `Database: connected (postgresql)`, `Object Storage: S3/R2 Ready`, `FFmpeg Renderer` & `FFprobe Validator: Available`.

| Issue | Cause | Exact Fix |
| --- | --- | --- |
| Render DB error `Network is unreachable` | Direct IPv6 Supabase URL used | Switch Supabase URL to **Session Pooler (`:5432`)** |
| First API call takes ~50s on Render Free | Render Free slept after 15m idle | Add free 5-min ping on `/api/v1/health` (UptimeRobot) or move backend to **HF Spaces Free (16 GB)** |
| Render Free crashes during AI transcribe | No `GEMINI_API_KEY` set (local Whisper exceeds 512 MB) | Set free `GEMINI_API_KEY` in Render env |
| Video preview won't play in browser | R2 CORS missing Vercel origin | Add exact `https://...vercel.app` with `GET, HEAD` & `Range` header in R2 CORS |

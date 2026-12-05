# ClipForge AI — API Contracts (`/api/v1`)

All protected routes require `Authorization: Bearer <access_token>` and enforce workspace ownership checks server-side.

## Health & Diagnostics
- `GET /api/v1/health` — Database status and binary/provider capability flags (`ffmpeg`, `ffprobe`, `yt_dlp`, `storage_backend`, configured AI keys).

## Authentication & Account (`/api/v1/auth`)
- `POST /api/v1/auth/register` — Creates user, default personal workspace, membership, and default Brand Kit; returns access + refresh tokens.
- `POST /api/v1/auth/login` — Authenticates credentials and issues access + rotating refresh token.
- `POST /api/v1/auth/refresh` — Rotates refresh token (revokes entire token family on reuse detection).
- `POST /api/v1/auth/logout` — Revokes active refresh token(s).
- `POST /api/v1/auth/password-reset/request` — Creates time-limited reset token.
- `POST /api/v1/auth/password-reset/confirm` — Resets password and revokes active sessions.
- `GET /api/v1/auth/me` — Returns current user and active workspace.
- `DELETE /api/v1/auth/me` — Requires password + `"DELETE"` confirmation; purges private workspace vault and marks user deleted.

## Projects (`/api/v1/projects`)
- `GET /api/v1/projects?status=active|archived|all&q=...`
- `POST /api/v1/projects`
- `GET /api/v1/projects/{project_id}`
- `PATCH /api/v1/projects/{project_id}`
- `DELETE /api/v1/projects/{project_id}` — Deletes project and cleans up stored media/render files.

## Media Ingestion (`/api/v1/media`) & Signed Storage (`/api/v1/storage`)
- `GET /api/v1/media/projects/{project_id}`
- `GET /api/v1/media/{media_id}`
- `POST /api/v1/media/projects/{project_id}/upload` — Multipart upload with extension, MIME, size, rights, and quota validation.
- `POST /api/v1/media/projects/{project_id}/upload-sessions` — Initializes chunked resumable upload.
- `PUT /api/v1/media/upload-sessions/{session_id}/chunk?offset=...` — Appends raw chunk bytes.
- `POST /api/v1/media/upload-sessions/{session_id}/complete` — Finalizes upload and queues FFprobe validation job.
- `POST /api/v1/media/projects/{project_id}/import-url` — SSRF-hardened adapter import (YouTube & direct `.mp4/.mov/.webm`).
- `DELETE /api/v1/media/{media_id}`
- `GET /api/v1/storage/signed/{token}` — Serves private assets via expiring HMAC-SHA256 tokens with HTTP `Range` (`206 Partial Content`).

## AI Studio (`/api/v1/studio`) & Jobs (`/api/v1/jobs`)
- `POST /api/v1/studio/media/{media_id}/analyze` — Queues audio extraction, transcription (EN/HI/Hinglish), OpenCV scene/subject tracking, and highlight ranking.
- `GET /api/v1/studio/media/{media_id}/transcript`
- `PATCH /api/v1/studio/transcripts/{transcript_id}/segments` — Persists user transcript edits.
- `GET /api/v1/studio/media/{media_id}/scenes`
- `GET /api/v1/studio/projects/{project_id}/candidates`
- `POST /api/v1/studio/candidates/{candidate_id}/select` — Promotes candidate to editable `Clip` + `EditVersion v1`.
- `POST /api/v1/studio/candidates/{candidate_id}/dismiss`
- `GET /api/v1/jobs/{job_id}`, `GET /api/v1/jobs/project/{project_id}`, `POST /api/v1/jobs/{job_id}/cancel`

## Video Editor, Brand Kits & Rendering (`/api/v1/editor`, `/api/v1/brand-kits`)
- `GET /api/v1/editor/projects/{project_id}/clips`
- `POST /api/v1/editor/projects/{project_id}/clips` — Creates manual clip from ready media.
- `GET /api/v1/editor/clips/{clip_id}`
- `PATCH /api/v1/editor/clips/{clip_id}` — Saves non-destructive edit version.
- `POST /api/v1/editor/clips/{clip_id}/undo` — Reverts to prior `EditVersion`.
- `POST /api/v1/editor/clips/{clip_id}/nl-edit` — Translates natural-language editing instructions into validated EDL mutations.
- `POST /api/v1/editor/clips/{clip_id}/render` — Queues isolated FFmpeg render with ASS captions, aspect crop, watermark, and post-render FFprobe check.
- `GET /api/v1/editor/renders/{render_job_id}`, `POST /api/v1/editor/renders/{render_job_id}/cancel`
- `GET|POST /api/v1/brand-kits`, `PATCH|DELETE /api/v1/brand-kits/{kit_id}`

## Social OAuth, Publishing & Analytics (`/api/v1/social`, `/api/v1/publishing`, `/api/v1/analytics`)
- `GET /api/v1/social/platforms`, `GET /api/v1/social/connections`
- `POST /api/v1/social/oauth/{platform}/authorize`, `POST /api/v1/social/oauth/{platform}/callback`
- `POST /api/v1/social/connections/{connection_id}/refresh`, `DELETE /api/v1/social/connections/{connection_id}`
- `POST /api/v1/publishing/suggest-metadata`
- `GET|POST /api/v1/publishing/jobs`, `POST /api/v1/publishing/jobs/{id}/retry`, `POST /api/v1/publishing/jobs/{id}/cancel`, `GET /api/v1/publishing/posts`
- `GET /api/v1/analytics/overview`, `POST /api/v1/analytics/posts/{id}/sync`, `GET /api/v1/analytics/usage-ledger`, `GET /api/v1/analytics/usage-ledger/export`, `GET /api/v1/analytics/admin/ops`

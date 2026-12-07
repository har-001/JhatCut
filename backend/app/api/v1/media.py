"""Media upload, resumable sessions, and SSRF-safe URL import endpoints."""

import os
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_authorized_project,
    get_client_ip,
    get_current_user,
    verify_workspace_access,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_requests
from app.models.entities import Job, MediaAsset, MediaProbe, UploadSession, User, Workspace
from app.schemas.media import (
    IngestResponse,
    MediaAssetOut,
    MediaProbeOut,
    UploadSessionCreate,
    UploadSessionOut,
    UrlImportRequest,
)
from app.services.audit import record_audit_event
from app.services.storage import get_storage_service
from app.services.url_import import UnsafeUrlError, UnsupportedSourceError, resolve_url_adapter
from app.services.usage import enforce_storage_quota
from app.workers.runner import enqueue_job

router = APIRouter(prefix="/media", tags=["media"])

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v", ".mkv"}
ALLOWED_VIDEO_MIMES = {
    "video/mp4",
    "video/quicktime",
    "video/webm",
    "video/x-matroska",
    "video/x-m4v",
    "application/octet-stream",
}


def _validate_upload_metadata(filename: str, mime_type: str, size_bytes: int, rights_confirmed: bool) -> None:
    settings = get_settings()
    if not rights_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm ownership or authorized usage rights for this media.",
        )
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file extension '{ext}'. Allowed: MP4, MOV, WEBM, M4V, MKV.",
        )
    clean_mime = mime_type.split(";")[0].strip().lower()
    if clean_mime not in ALLOWED_VIDEO_MIMES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported MIME type '{clean_mime}'.",
        )
    if size_bytes <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File cannot be empty.")
    if size_bytes > settings.upload_max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size ({settings.UPLOAD_MAX_MB} MB).",
        )


def serialize_media_asset(asset: MediaAsset, user_id: str, db: Session) -> MediaAssetOut:
    storage = get_storage_service()
    probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == asset.id).first()
    preview_key = asset.proxy_storage_key or (asset.storage_key if asset.status == "ready" else None)
    preview_url = storage.create_signed_url(preview_key, user_id=user_id) if preview_key else None
    thumb_url = (
        storage.create_signed_url(asset.thumbnail_storage_key, user_id=user_id)
        if asset.thumbnail_storage_key
        else None
    )
    return MediaAssetOut(
        id=asset.id,
        project_id=asset.project_id,
        source_type=asset.source_type,
        source_url=asset.source_url,
        original_filename=asset.original_filename,
        mime_type=asset.mime_type,
        size_bytes=asset.size_bytes,
        rights_confirmed=asset.rights_confirmed,
        status=asset.status,
        error_message=asset.error_message,
        created_at=asset.created_at,
        probe=MediaProbeOut.model_validate(probe) if probe else None,
        preview_url=preview_url,
        thumbnail_url=thumb_url,
    )


@router.get("/projects/{project_id}", response_model=List[MediaAssetOut])
def list_project_media(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    assets = (
        db.query(MediaAsset)
        .filter(MediaAsset.project_id == project.id)
        .order_by(MediaAsset.created_at.desc())
        .all()
    )
    return [serialize_media_asset(a, user.id, db) for a in assets]


@router.get("/{media_id}", response_model=MediaAssetOut)
def get_media_asset(
    media_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    verify_workspace_access(asset.workspace_id, user, db)
    return serialize_media_asset(asset, user.id, db)


@router.post(
    "/projects/{project_id}/upload",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_requests("media_upload", max_per_minute=20))],
)
def upload_local_video(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    rights_confirmed: bool = Form(False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    ws = db.query(Workspace).filter(Workspace.id == project.workspace_id).first()
    assert ws is not None

    filename = os.path.basename(file.filename or "upload.mp4")
    mime_type = file.content_type or "video/mp4"

    # Measure size without loading giant videos into RAM
    file.file.seek(0, os.SEEK_END)
    size_bytes = file.file.tell()
    file.file.seek(0)

    _validate_upload_metadata(filename, mime_type, size_bytes, rights_confirmed)
    enforce_storage_quota(ws, size_bytes, db)

    storage = get_storage_service()
    storage_key = storage.build_key(project.workspace_id, "originals", filename)
    written = storage.put_fileobj(storage_key, file.file)

    asset = MediaAsset(
        project_id=project.id,
        workspace_id=project.workspace_id,
        owner_id=user.id,
        source_type="upload",
        original_filename=filename,
        storage_key=storage_key,
        mime_type=mime_type,
        size_bytes=written,
        rights_confirmed=True,
        status="uploaded",
    )
    db.add(asset)
    db.flush()

    job = Job(
        workspace_id=project.workspace_id,
        user_id=user.id,
        job_type="media_probe",
        resource_id=asset.id,
        status="created",
        stage="created",
        progress=0,
    )
    db.add(job)
    record_audit_event(
        db,
        action="media.uploaded",
        resource_type="media_asset",
        resource_id=asset.id,
        user_id=user.id,
        workspace_id=project.workspace_id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(asset)
    db.refresh(job)

    enqueue_job(job.id)
    db.refresh(asset)
    db.refresh(job)

    return IngestResponse(
        media=serialize_media_asset(asset, user.id, db),
        job_id=job.id,
        job_status=job.status,
    )


@router.post(
    "/projects/{project_id}/upload-sessions",
    response_model=UploadSessionOut,
    status_code=status.HTTP_201_CREATED,
)
def init_upload_session(
    project_id: str,
    payload: UploadSessionCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    ws = db.query(Workspace).filter(Workspace.id == project.workspace_id).first()
    assert ws is not None

    _validate_upload_metadata(
        payload.filename,
        payload.mime_type,
        payload.total_bytes,
        payload.rights_confirmed,
    )
    enforce_storage_quota(ws, payload.total_bytes, db)

    storage = get_storage_service()
    storage_key = storage.build_key(project.workspace_id, "originals", payload.filename)
    session_row = UploadSession(
        project_id=project.id,
        workspace_id=project.workspace_id,
        owner_id=user.id,
        filename=os.path.basename(payload.filename),
        mime_type=payload.mime_type,
        total_bytes=payload.total_bytes,
        uploaded_bytes=0,
        status="initialized",
        storage_key=storage_key,
        rights_confirmed=True,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return UploadSessionOut.model_validate(session_row)


@router.put("/upload-sessions/{session_id}/chunk", response_model=UploadSessionOut)
async def upload_session_chunk(
    session_id: str,
    request: Request,
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session_row = db.query(UploadSession).filter(UploadSession.id == session_id).first()
    if not session_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found")
    verify_workspace_access(session_row.workspace_id, user, db)
    if session_row.status in ("completed", "aborted"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Session already {session_row.status}")

    chunk = await request.body()
    if not chunk:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty upload chunk")
    if offset < 0 or offset + len(chunk) > session_row.total_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chunk offset exceeds declared total size")

    storage = get_storage_service()
    new_size = storage.append_chunk(session_row.storage_key, offset=offset, chunk=chunk)
    session_row.uploaded_bytes = new_size
    session_row.status = "uploading"
    db.commit()
    db.refresh(session_row)
    return UploadSessionOut.model_validate(session_row)


@router.post("/upload-sessions/{session_id}/complete", response_model=IngestResponse)
def complete_upload_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session_row = db.query(UploadSession).filter(UploadSession.id == session_id).first()
    if not session_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload session not found")
    verify_workspace_access(session_row.workspace_id, user, db)

    storage = get_storage_service()
    actual_size = storage.staging_size_bytes(session_row.storage_key)
    if actual_size <= 0 or actual_size != session_row.total_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Incomplete upload: received {actual_size} of {session_row.total_bytes} bytes.",
        )

    actual_size = storage.finalize_chunked_upload(session_row.storage_key)
    session_row.status = "completed"
    asset = MediaAsset(
        project_id=session_row.project_id,
        workspace_id=session_row.workspace_id,
        owner_id=user.id,
        source_type="upload",
        original_filename=session_row.filename,
        storage_key=session_row.storage_key,
        mime_type=session_row.mime_type,
        size_bytes=actual_size,
        rights_confirmed=session_row.rights_confirmed,
        status="uploaded",
    )
    db.add(asset)
    db.flush()

    job = Job(
        workspace_id=session_row.workspace_id,
        user_id=user.id,
        job_type="media_probe",
        resource_id=asset.id,
        status="created",
        stage="created",
        progress=0,
    )
    db.add(job)
    db.commit()
    db.refresh(asset)
    db.refresh(job)

    enqueue_job(job.id)
    db.refresh(asset)
    db.refresh(job)

    return IngestResponse(
        media=serialize_media_asset(asset, user.id, db),
        job_id=job.id,
        job_status=job.status,
    )


@router.post(
    "/projects/{project_id}/import-url",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_requests("url_import", max_per_minute=15))],
)
def import_from_url(
    project_id: str,
    payload: UrlImportRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.rights_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rights confirmation is required before importing remote media.",
        )
    project = get_authorized_project(project_id, user, db)
    ws = db.query(Workspace).filter(Workspace.id == project.workspace_id).first()
    assert ws is not None
    enforce_storage_quota(ws, 1024 * 1024, db)

    try:
        plan = resolve_url_adapter(payload.url)
    except UnsafeUrlError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except UnsupportedSourceError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    storage = get_storage_service()
    filename = (
        f"yt_{plan.youtube_video_id}.mp4"
        if plan.adapter == "youtube" and plan.youtube_video_id
        else os.path.basename(plan.normalized_url.split("?")[0]) or "imported.mp4"
    )
    storage_key = storage.build_key(project.workspace_id, "originals", filename)

    asset = MediaAsset(
        project_id=project.id,
        workspace_id=project.workspace_id,
        owner_id=user.id,
        source_type="url_import",
        source_url=plan.normalized_url,
        original_filename=payload.title or filename,
        storage_key=storage_key,
        mime_type="video/mp4",
        size_bytes=0,
        rights_confirmed=True,
        status="uploaded",
    )
    db.add(asset)
    db.flush()

    job = Job(
        workspace_id=project.workspace_id,
        user_id=user.id,
        job_type="media_probe",
        resource_id=asset.id,
        status="created",
        stage="created",
        progress=0,
    )
    db.add(job)
    record_audit_event(
        db,
        action="media.url_import_queued",
        resource_type="media_asset",
        resource_id=asset.id,
        user_id=user.id,
        workspace_id=project.workspace_id,
        ip_address=get_client_ip(request),
        metadata={"adapter": plan.adapter},
    )
    db.commit()
    db.refresh(asset)
    db.refresh(job)

    enqueue_job(job.id)
    db.refresh(asset)
    db.refresh(job)

    return IngestResponse(
        media=serialize_media_asset(asset, user.id, db),
        job_id=job.id,
        job_status=job.status,
    )


@router.delete("/{media_id}")
def delete_media_asset(
    media_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    verify_workspace_access(asset.workspace_id, user, db)
    storage = get_storage_service()
    storage.delete(asset.storage_key)
    if asset.proxy_storage_key:
        storage.delete(asset.proxy_storage_key)
    if asset.thumbnail_storage_key:
        storage.delete(asset.thumbnail_storage_key)
    db.delete(asset)
    db.commit()
    return {"status": "deleted", "media_id": media_id}

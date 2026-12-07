"""Publishing queue, scheduling, idempotency, retry reconciliation, and metadata assistance."""

import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_authorized_project,
    get_client_ip,
    get_current_user,
    get_user_default_workspace,
    verify_workspace_access,
)
from app.core.database import get_db, session_scope
from app.core.security import decrypt_secret
from app.models.entities import (
    Clip,
    Job,
    PublishAttempt,
    PublishedPost,
    PublishJob,
    RenderAsset,
    SocialConnection,
    User,
)
from app.schemas.social import (
    MetadataSuggestRequest,
    PublishedPostOut,
    PublishJobCreateRequest,
    PublishJobOut,
)
from app.services.ai_engine.highlight_ranker import generate_social_metadata
from app.services.audit import record_audit_event
from app.services.social.adapters import get_social_adapter
from app.services.storage import get_storage_service
from app.workers.runner import enqueue_job, register_job_handler

router = APIRouter(prefix="/publishing", tags=["publishing"])


def _get_adapter(platform: str):
    return get_social_adapter(platform)


def _run_publish_post_job(job_id: str) -> None:
    storage = get_storage_service()
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        pjob = db.query(PublishJob).filter(PublishJob.id == job.resource_id).first()
        if not pjob:
            raise ValueError("PublishJob not found")
        if pjob.status == "published":
            job.status = "succeeded"
            job.progress = 100
            return

        # Reconcile existing published post before attempting duplicate upload
        existing_post = db.query(PublishedPost).filter(PublishedPost.publish_job_id == pjob.id).first()
        if existing_post:
            pjob.status = "published"
            job.status = "succeeded"
            job.progress = 100
            return

        conn = db.query(SocialConnection).filter(SocialConnection.id == pjob.social_connection_id).first()
        asset = db.query(RenderAsset).filter(RenderAsset.id == pjob.render_asset_id).first()
        if not conn or not asset:
            raise ValueError("Social connection or rendered video missing")

        pjob.status = "uploading"
        pjob.attempt_count += 1
        attempt_no = pjob.attempt_count
        access_token = decrypt_secret(conn.encrypted_access_token)
        asset_storage_key = asset.storage_key
        adapter = _get_adapter(pjob.platform)
        meta = dict(conn.metadata_json or {})
        if storage.is_s3 and "public_video_url" not in meta:
            meta["public_video_url"] = storage.create_signed_url(
                asset_storage_key,
                user_id=pjob.owner_id,
                ttl_seconds=1800,
            )

        pjob_id = pjob.id
        workspace_id = pjob.workspace_id
        platform = pjob.platform
        title = pjob.title
        caption = pjob.caption
        hashtags = list(pjob.hashtags or [])
        visibility = pjob.visibility
        scheduled_for = pjob.scheduled_for

    with session_scope() as db:
        j = db.query(Job).filter(Job.id == job_id).first()
        if j:
            j.status = "processing"
            j.stage = "uploading_to_platform"
            j.progress = 35

    with storage.open_local_copy(asset_storage_key) as video_path:
        outcome = adapter.publish_video(
            access_token=access_token,
            video_path=video_path,
            title=title,
            caption=caption,
            hashtags=hashtags,
            visibility=visibility,
            scheduled_for=scheduled_for,
            metadata=meta,
        )

    with session_scope() as db:
        pjob = db.query(PublishJob).filter(PublishJob.id == pjob_id).first()
        j = db.query(Job).filter(Job.id == job_id).first()
        if not pjob:
            return

        db.add(
            PublishAttempt(
                publish_job_id=pjob.id,
                attempt_number=attempt_no,
                request_payload_json={"title": title, "visibility": visibility, "platform": platform},
                response_payload_json=outcome.raw_response,
                status=outcome.status,
                error_message=outcome.error_message,
            )
        )

        if outcome.status in ("published", "processing"):
            pjob.status = outcome.status
            pjob.last_error = None
            if outcome.platform_post_id:
                db.add(
                    PublishedPost(
                        publish_job_id=pjob.id,
                        workspace_id=workspace_id,
                        platform=platform,
                        platform_post_id=outcome.platform_post_id,
                        canonical_url=outcome.canonical_url,
                        metrics_json={},
                    )
                )
            if j:
                j.status = "succeeded"
                j.stage = outcome.status
                j.progress = 100
                j.result_json = {"platform_post_id": outcome.platform_post_id, "canonical_url": outcome.canonical_url}
        else:
            pjob.status = "failed"
            pjob.last_error = outcome.error_message or "Platform API rejected publish"
            if j:
                j.status = "failed"
                j.stage = "failed"
                j.error_message = pjob.last_error


register_job_handler("publish_post", _run_publish_post_job)


@router.post("/suggest-metadata")
def suggest_platform_metadata(
    payload: MetadataSuggestRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip = db.query(Clip).filter(Clip.id == payload.clip_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    get_authorized_project(clip.project_id, user, db)
    excerpt = " ".join(str(c.get("text") or "") for c in (clip.captions_json or []))
    return generate_social_metadata(clip.title, excerpt, payload.platform)


@router.get("/jobs", response_model=List[PublishJobOut])
def list_publish_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    rows = (
        db.query(PublishJob)
        .filter(PublishJob.workspace_id == ws.id)
        .order_by(PublishJob.created_at.desc())
        .limit(50)
        .all()
    )
    return [PublishJobOut.model_validate(r) for r in rows]


@router.get("/posts", response_model=List[PublishedPostOut])
def list_published_posts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    rows = (
        db.query(PublishedPost)
        .filter(PublishedPost.workspace_id == ws.id)
        .order_by(PublishedPost.published_at.desc())
        .limit(50)
        .all()
    )
    return [PublishedPostOut.model_validate(r) for r in rows]


@router.post("/jobs", response_model=PublishJobOut, status_code=status.HTTP_202_ACCEPTED)
def create_publish_job(
    payload: PublishJobCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = get_user_default_workspace(user, db)

    idem = payload.idempotency_key or uuid.uuid4().hex
    existing = db.query(PublishJob).filter(PublishJob.idempotency_key == idem).first()
    if existing:
        verify_workspace_access(existing.workspace_id, user, db)
        return PublishJobOut.model_validate(existing)

    asset = db.query(RenderAsset).filter(RenderAsset.id == payload.render_asset_id).first()
    if not asset or asset.workspace_id != ws.id or not asset.probe_verified:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verified rendered MP4 asset not found")

    conn = db.query(SocialConnection).filter(SocialConnection.id == payload.social_connection_id).first()
    if not conn or conn.workspace_id != ws.id or conn.status != "connected":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Active connected social account required")

    adapter = _get_adapter(conn.platform)
    if payload.scheduled_for and not adapter.supports_scheduling:
        # Honest platform scheduling notice: queue internally until scheduled_for when platform has no native publishAt
        pass

    pjob = PublishJob(
        workspace_id=ws.id,
        owner_id=user.id,
        render_asset_id=asset.id,
        social_connection_id=conn.id,
        platform=conn.platform,
        idempotency_key=idem,
        title=payload.title.strip(),
        caption=payload.caption.strip(),
        hashtags=payload.hashtags,
        visibility=payload.visibility,
        scheduled_for=payload.scheduled_for,
        status="queued",
    )
    db.add(pjob)
    db.flush()

    record_audit_event(
        db,
        action="publish.queued",
        resource_type="publish_job",
        resource_id=pjob.id,
        user_id=user.id,
        workspace_id=ws.id,
        ip_address=get_client_ip(request),
        metadata={"platform": conn.platform, "scheduled": bool(payload.scheduled_for)},
    )

    if payload.scheduled_for is None:
        job = Job(
            workspace_id=ws.id,
            user_id=user.id,
            job_type="publish_post",
            resource_id=pjob.id,
            idempotency_key=f"pub_{idem}",
            status="created",
            stage="created",
            progress=0,
        )
        db.add(job)
        db.commit()
        db.refresh(pjob)
        db.refresh(job)
        enqueue_job(job.id)
        db.refresh(pjob)
    else:
        db.commit()
        db.refresh(pjob)

    return PublishJobOut.model_validate(pjob)


@router.post("/jobs/{publish_job_id}/retry", response_model=PublishJobOut)
def retry_publish_job(
    publish_job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pjob = db.query(PublishJob).filter(PublishJob.id == publish_job_id).first()
    if not pjob:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publish job not found")
    verify_workspace_access(pjob.workspace_id, user, db)

    if pjob.status == "published":
        return PublishJobOut.model_validate(pjob)

    pjob.status = "queued"
    job = Job(
        workspace_id=pjob.workspace_id,
        user_id=user.id,
        job_type="publish_post",
        resource_id=pjob.id,
        status="created",
        stage="retry_queued",
        progress=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    enqueue_job(job.id)
    db.refresh(pjob)
    return PublishJobOut.model_validate(pjob)


@router.post("/jobs/{publish_job_id}/cancel", response_model=PublishJobOut)
def cancel_publish_job(
    publish_job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pjob = db.query(PublishJob).filter(PublishJob.id == publish_job_id).first()
    if not pjob:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Publish job not found")
    verify_workspace_access(pjob.workspace_id, user, db)
    if pjob.status in ("published", "cancelled"):
        return PublishJobOut.model_validate(pjob)
    pjob.status = "cancelled"
    db.commit()
    db.refresh(pjob)
    return PublishJobOut.model_validate(pjob)

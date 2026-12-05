"""Clip Editor, EDL versioning, natural-language assistant, and render queue endpoints."""

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_authorized_project, get_current_user, verify_workspace_access
from app.core.database import get_db
from app.models.entities import (
    BrandKit,
    Clip,
    EditVersion,
    Job,
    MediaAsset,
    MediaProbe,
    Project,
    RenderAsset,
    RenderJob,
    User,
)
from app.schemas.editor import (
    ClipCreateRequest,
    ClipDetailOut,
    ClipPatchRequest,
    EditVersionOut,
    NLCommandRequest,
    NLCommandResponse,
    RenderAssetOut,
    RenderJobOut,
    RenderTriggerRequest,
)
from app.services.ai_engine.nl_editor import apply_nl_command_to_edl
from app.services.ai_engine.renderer import FAST_PRESET_DIMENSIONS, PRESET_DIMENSIONS
from app.services.storage import get_storage_service
from app.workers.runner import enqueue_job

router = APIRouter(prefix="/editor", tags=["editor"])


def _edl_from_clip(clip: Clip) -> Dict[str, Any]:
    return {
        "title": clip.title,
        "start_ms": clip.start_ms,
        "end_ms": clip.end_ms,
        "aspect_ratio": clip.aspect_ratio,
        "crop_config": dict(clip.crop_config or {}),
        "captions_json": list(clip.captions_json or []),
        "caption_style_json": dict(clip.caption_style_json or {}),
        "overlays_json": list(clip.overlays_json or []),
        "audio_config_json": dict(clip.audio_config_json or {}),
    }


def _apply_edl_to_clip(clip: Clip, edl: Dict[str, Any]) -> None:
    clip.title = str(edl.get("title") or clip.title)[:180]
    clip.start_ms = int(edl["start_ms"])
    clip.end_ms = int(edl["end_ms"])
    clip.aspect_ratio = str(edl.get("aspect_ratio") or "9:16")
    clip.crop_config = dict(edl.get("crop_config") or {})
    clip.captions_json = list(edl.get("captions_json") or [])
    clip.caption_style_json = dict(edl.get("caption_style_json") or {})
    clip.overlays_json = list(edl.get("overlays_json") or [])
    clip.audio_config_json = dict(edl.get("audio_config_json") or {})


def _serialize_render_job(rj: RenderJob, user_id: str, db: Session) -> RenderJobOut:
    storage = get_storage_service()
    asset_out = None
    if rj.output_asset_id:
        ra = db.query(RenderAsset).filter(RenderAsset.id == rj.output_asset_id).first()
        if ra:
            asset_out = RenderAssetOut(
                id=ra.id,
                clip_id=ra.clip_id,
                format=ra.format,
                width=ra.width,
                height=ra.height,
                duration_ms=ra.duration_ms,
                size_bytes=ra.size_bytes,
                checksum_sha256=ra.checksum_sha256,
                probe_verified=ra.probe_verified,
                stream_url=storage.create_signed_url(ra.storage_key, user_id=user_id, ttl_seconds=1800),
                download_url=storage.create_signed_url(ra.storage_key, user_id=user_id, ttl_seconds=1800, download=True),
                thumbnail_url=(
                    storage.create_signed_url(ra.thumbnail_storage_key, user_id=user_id, ttl_seconds=1800)
                    if ra.thumbnail_storage_key
                    else None
                ),
                created_at=ra.created_at,
            )
    return RenderJobOut(
        id=rj.id,
        clip_id=rj.clip_id,
        job_id=rj.job_id,
        preset_name=rj.preset_name,
        format=rj.format,
        resolution=rj.resolution,
        status=rj.status,
        progress=rj.progress,
        stage_message=rj.stage_message,
        error_message=rj.error_message,
        output_asset=asset_out,
        created_at=rj.created_at,
        updated_at=rj.updated_at,
    )


def _serialize_clip_detail(clip: Clip, user_id: str, db: Session) -> ClipDetailOut:
    storage = get_storage_service()
    media = db.query(MediaAsset).filter(MediaAsset.id == clip.media_asset_id).first()
    probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == clip.media_asset_id).first()
    versions = (
        db.query(EditVersion)
        .filter(EditVersion.clip_id == clip.id)
        .order_by(EditVersion.version_number.desc())
        .all()
    )
    render_jobs = (
        db.query(RenderJob)
        .filter(RenderJob.clip_id == clip.id)
        .order_by(RenderJob.created_at.desc())
        .all()
    )
    preview_key = (media.proxy_storage_key or media.storage_key) if media else None
    return ClipDetailOut(
        id=clip.id,
        project_id=clip.project_id,
        media_asset_id=clip.media_asset_id,
        candidate_id=clip.candidate_id,
        title=clip.title,
        start_ms=clip.start_ms,
        end_ms=clip.end_ms,
        aspect_ratio=clip.aspect_ratio,
        crop_config=clip.crop_config or {},
        captions_json=clip.captions_json or [],
        caption_style_json=clip.caption_style_json or {},
        overlays_json=clip.overlays_json or [],
        audio_config_json=clip.audio_config_json or {},
        brand_kit_id=clip.brand_kit_id,
        status=clip.status,
        source_preview_url=(
            storage.create_signed_url(preview_key, user_id=user_id, ttl_seconds=1800) if preview_key else None
        ),
        source_duration_ms=probe.duration_ms if probe else 0,
        source_width=probe.width if probe else 0,
        source_height=probe.height if probe else 0,
        version_count=len(versions),
        versions=[EditVersionOut.model_validate(v) for v in versions],
        renders=[_serialize_render_job(rj, user_id, db) for rj in render_jobs],
        created_at=clip.created_at,
        updated_at=clip.updated_at,
    )


def _get_authorized_clip(clip_id: str, user: User, db: Session) -> tuple[Clip, Project]:
    clip = db.query(Clip).filter(Clip.id == clip_id).first()
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    project = get_authorized_project(clip.project_id, user, db)
    return clip, project


@router.get("/projects/{project_id}/clips", response_model=List[ClipDetailOut])
def list_project_clips(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    clips = db.query(Clip).filter(Clip.project_id == project.id).order_by(Clip.updated_at.desc()).all()
    return [_serialize_clip_detail(c, user.id, db) for c in clips]


@router.post("/projects/{project_id}/clips", response_model=ClipDetailOut, status_code=status.HTTP_201_CREATED)
def create_manual_clip(
    project_id: str,
    payload: ClipCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    media = (
        db.query(MediaAsset)
        .filter(MediaAsset.id == payload.media_asset_id, MediaAsset.project_id == project.id)
        .first()
    )
    if not media or media.status != "ready":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ready media asset not found in project")
    probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == media.id).first()
    max_dur = probe.duration_ms if probe else payload.end_ms
    if payload.start_ms >= payload.end_ms or payload.end_ms > max_dur:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid clip start/end bounds")

    clip = Clip(
        project_id=project.id,
        media_asset_id=media.id,
        owner_id=user.id,
        title=payload.title.strip(),
        start_ms=payload.start_ms,
        end_ms=payload.end_ms,
        aspect_ratio=payload.aspect_ratio,
        crop_config={"mode": "manual", "center_x": 0.5, "center_y": 0.45},
        captions_json=[],
        caption_style_json={
            "enabled": True,
            "font_family": "Arial",
            "font_size": 46,
            "primary_color": "#FFFFFF",
            "outline_color": "#090C15",
            "highlight_color": "#38BDF8",
            "position": "bottom",
            "uppercase": False,
        },
        overlays_json=[],
        audio_config_json={"volume": 1.0, "normalize": True},
        brand_kit_id=project.brand_kit_id,
    )
    db.add(clip)
    db.flush()
    db.add(
        EditVersion(
            clip_id=clip.id,
            version_number=1,
            edl_json=_edl_from_clip(clip),
            summary="Manual clip created",
            created_by=user.id,
        )
    )
    db.commit()
    db.refresh(clip)
    return _serialize_clip_detail(clip, user.id, db)


@router.get("/clips/{clip_id}", response_model=ClipDetailOut)
def get_clip_detail(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_authorized_clip(clip_id, user, db)
    return _serialize_clip_detail(clip, user.id, db)


@router.patch("/clips/{clip_id}", response_model=ClipDetailOut)
def update_clip(
    clip_id: str,
    payload: ClipPatchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, project = _get_authorized_clip(clip_id, user, db)
    probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == clip.media_asset_id).first()
    max_dur = probe.duration_ms if probe else 3600 * 1000

    new_start = payload.start_ms if payload.start_ms is not None else clip.start_ms
    new_end = payload.end_ms if payload.end_ms is not None else clip.end_ms
    if new_start < 0 or new_end <= new_start or new_end > max_dur:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid trim range [{new_start}ms..{new_end}ms] for source duration {max_dur}ms",
        )

    if payload.title is not None:
        clip.title = payload.title.strip()
    clip.start_ms = new_start
    clip.end_ms = new_end
    if payload.aspect_ratio is not None:
        clip.aspect_ratio = payload.aspect_ratio
    if payload.crop_config is not None:
        clip.crop_config = payload.crop_config
    if payload.captions_json is not None:
        clip.captions_json = payload.captions_json
    if payload.caption_style_json is not None:
        clip.caption_style_json = payload.caption_style_json
    if payload.overlays_json is not None:
        clip.overlays_json = payload.overlays_json
    if payload.audio_config_json is not None:
        clip.audio_config_json = payload.audio_config_json
    if payload.brand_kit_id is not None:
        kit = (
            db.query(BrandKit)
            .filter(BrandKit.id == payload.brand_kit_id, BrandKit.workspace_id == project.workspace_id)
            .first()
        )
        if not kit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand kit not found")
        clip.brand_kit_id = kit.id
        if kit.watermark_text:
            overlays = [o for o in (clip.overlays_json or []) if o.get("type") != "watermark"]
            overlays.append(
                {
                    "type": "watermark",
                    "text": kit.watermark_text,
                    "position": kit.watermark_position,
                    "opacity": kit.watermark_opacity,
                }
            )
            clip.overlays_json = overlays

    latest = (
        db.query(EditVersion)
        .filter(EditVersion.clip_id == clip.id)
        .order_by(EditVersion.version_number.desc())
        .first()
    )
    next_ver = (latest.version_number + 1) if latest else 1
    db.add(
        EditVersion(
            clip_id=clip.id,
            version_number=next_ver,
            edl_json=_edl_from_clip(clip),
            summary=payload.summary,
            created_by=user.id,
        )
    )
    db.commit()
    db.refresh(clip)
    return _serialize_clip_detail(clip, user.id, db)


@router.post("/clips/{clip_id}/undo", response_model=ClipDetailOut)
def undo_clip_edit(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_authorized_clip(clip_id, user, db)
    versions = (
        db.query(EditVersion)
        .filter(EditVersion.clip_id == clip.id)
        .order_by(EditVersion.version_number.desc())
        .limit(2)
        .all()
    )
    if len(versions) < 2:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No earlier edit version to undo")

    previous = versions[1]
    _apply_edl_to_clip(clip, previous.edl_json)
    db.delete(versions[0])
    db.commit()
    db.refresh(clip)
    return _serialize_clip_detail(clip, user.id, db)


@router.post("/clips/{clip_id}/nl-edit", response_model=NLCommandResponse)
def execute_nl_edit(
    clip_id: str,
    payload: NLCommandRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_authorized_clip(clip_id, user, db)
    if payload.command.strip().lower() in ("undo", "revert", "undo last edit"):
        versions = (
            db.query(EditVersion)
            .filter(EditVersion.clip_id == clip.id)
            .order_by(EditVersion.version_number.desc())
            .limit(2)
            .all()
        )
        if len(versions) < 2:
            return NLCommandResponse(
                applied=False,
                message="Nothing to undo yet.",
                operations=[],
                clip=_serialize_clip_detail(clip, user.id, db),
            )
        _apply_edl_to_clip(clip, versions[1].edl_json)
        db.delete(versions[0])
        db.commit()
        db.refresh(clip)
        return NLCommandResponse(
            applied=True,
            message="Reverted clip to previous edit version.",
            operations=["Undo last edit"],
            clip=_serialize_clip_detail(clip, user.id, db),
        )

    probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == clip.media_asset_id).first()
    max_dur = probe.duration_ms if probe else clip.end_ms
    outcome = apply_nl_command_to_edl(payload.command, _edl_from_clip(clip), max_duration_ms=max_dur)

    if outcome.applied:
        _apply_edl_to_clip(clip, outcome.updated_edl)
        latest = (
            db.query(EditVersion)
            .filter(EditVersion.clip_id == clip.id)
            .order_by(EditVersion.version_number.desc())
            .first()
        )
        next_ver = (latest.version_number + 1) if latest else 1
        db.add(
            EditVersion(
                clip_id=clip.id,
                version_number=next_ver,
                edl_json=outcome.updated_edl,
                command_text=payload.command.strip(),
                summary=outcome.summary[:255],
                created_by=user.id,
            )
        )
        db.commit()
        db.refresh(clip)

    return NLCommandResponse(
        applied=outcome.applied,
        message=outcome.message,
        operations=outcome.operations,
        clip=_serialize_clip_detail(clip, user.id, db),
    )


@router.post("/clips/{clip_id}/render", response_model=RenderJobOut, status_code=status.HTTP_202_ACCEPTED)
def start_clip_render(
    clip_id: str,
    payload: RenderTriggerRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, project = _get_authorized_clip(clip_id, user, db)
    dims_map = FAST_PRESET_DIMENSIONS if payload.preset_name == "fast" else PRESET_DIMENSIONS
    w, h = dims_map.get(clip.aspect_ratio, dims_map["9:16"])

    rjob = RenderJob(
        clip_id=clip.id,
        project_id=project.id,
        workspace_id=project.workspace_id,
        owner_id=user.id,
        preset_name=payload.preset_name,
        format=payload.format,
        resolution=f"{w}x{h}",
        status="created",
        progress=0,
        stage_message="Queued for FFmpeg render",
    )
    db.add(rjob)
    db.flush()

    job = Job(
        workspace_id=project.workspace_id,
        user_id=user.id,
        job_type="render_clip",
        resource_id=rjob.id,
        status="created",
        stage="created",
        progress=0,
    )
    db.add(job)
    db.flush()
    rjob.job_id = job.id
    db.commit()
    db.refresh(rjob)

    enqueue_job(job.id)
    db.refresh(rjob)
    return _serialize_render_job(rjob, user.id, db)


@router.get("/renders/{render_job_id}", response_model=RenderJobOut)
def get_render_job(
    render_job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rj = db.query(RenderJob).filter(RenderJob.id == render_job_id).first()
    if not rj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job not found")
    verify_workspace_access(rj.workspace_id, user, db)
    return _serialize_render_job(rj, user.id, db)


@router.post("/renders/{render_job_id}/cancel", response_model=RenderJobOut)
def cancel_render_job(
    render_job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rj = db.query(RenderJob).filter(RenderJob.id == render_job_id).first()
    if not rj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Render job not found")
    verify_workspace_access(rj.workspace_id, user, db)
    if rj.status in ("succeeded", "failed", "cancelled"):
        return _serialize_render_job(rj, user.id, db)
    if rj.job_id:
        job = db.query(Job).filter(Job.id == rj.job_id).first()
        if job:
            job.cancel_requested = True
            if job.status in ("created", "queued"):
                job.status = "cancelled"
                job.stage = "cancelled"
    rj.status = "cancelled"
    rj.stage_message = "Cancelled by user"
    db.commit()
    db.refresh(rj)
    return _serialize_render_job(rj, user.id, db)

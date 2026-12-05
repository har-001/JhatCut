"""AI Studio endpoints: analysis triggering, transcript editing, scenes, and candidate clip selection."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_authorized_project, get_current_user, verify_workspace_access
from app.core.database import get_db
from app.models.entities import (
    Clip,
    ClipCandidate,
    EditVersion,
    Job,
    MediaAsset,
    MediaProbe,
    Scene,
    Transcript,
    TranscriptSegment,
    User,
    Workspace,
)
from app.schemas.studio import (
    AnalyzeMediaRequest,
    ClipCandidateOut,
    JobOut,
    SceneOut,
    TranscriptOut,
    TranscriptPatchRequest,
    TranscriptSegmentOut,
)
from app.services.usage import enforce_minutes_quota
from app.workers.runner import enqueue_job

router = APIRouter(prefix="/studio", tags=["studio"])


@router.post("/media/{media_id}/analyze", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def analyze_media(
    media_id: str,
    payload: AnalyzeMediaRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    media = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
    if not media:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    ws = verify_workspace_access(media.workspace_id, user, db)
    if media.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Media is not ready for AI analysis (status={media.status}).",
        )
    probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == media.id).first()
    if not probe:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Media probe missing")

    req_minutes = max(0.1, probe.duration_ms / 60000.0)
    enforce_minutes_quota(ws, req_minutes, db)

    job = Job(
        workspace_id=media.workspace_id,
        user_id=user.id,
        job_type="analyze_clips",
        resource_id=media.id,
        status="created",
        stage="created",
        progress=0,
        payload_json=payload.model_dump(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    enqueue_job(job.id)
    db.refresh(job)
    return JobOut.model_validate(job)


@router.get("/media/{media_id}/transcript", response_model=TranscriptOut)
def get_transcript(
    media_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    media = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
    if not media:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    verify_workspace_access(media.workspace_id, user, db)

    tr = db.query(Transcript).filter(Transcript.media_asset_id == media.id).first()
    if not tr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transcript not yet generated")
    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.transcript_id == tr.id)
        .order_by(TranscriptSegment.idx.asc())
        .all()
    )
    return TranscriptOut(
        id=tr.id,
        media_asset_id=tr.media_asset_id,
        provider=tr.provider,
        model_name=tr.model_name,
        language=tr.language,
        detected_language=tr.detected_language,
        confidence_avg=tr.confidence_avg,
        full_text=tr.full_text,
        warnings=tr.warnings or [],
        segments=[TranscriptSegmentOut.model_validate(s) for s in segs],
    )


@router.patch("/transcripts/{transcript_id}/segments", response_model=TranscriptOut)
def patch_transcript_segments(
    transcript_id: str,
    payload: TranscriptPatchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.query(Transcript).filter(Transcript.id == transcript_id).first()
    if not tr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transcript not found")
    media = db.query(MediaAsset).filter(MediaAsset.id == tr.media_asset_id).first()
    assert media is not None
    verify_workspace_access(media.workspace_id, user, db)

    updates = {u.id: u for u in payload.segments}
    segs = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.transcript_id == tr.id)
        .order_by(TranscriptSegment.idx.asc())
        .all()
    )
    for seg in segs:
        if seg.id in updates:
            u = updates[seg.id]
            seg.text = u.text.strip()
            if u.start_ms is not None:
                seg.start_ms = u.start_ms
            if u.end_ms is not None and u.end_ms > seg.start_ms:
                seg.end_ms = u.end_ms

    tr.full_text = " ".join(s.text for s in segs).strip()
    db.commit()
    db.refresh(tr)
    return TranscriptOut(
        id=tr.id,
        media_asset_id=tr.media_asset_id,
        provider=tr.provider,
        model_name=tr.model_name,
        language=tr.language,
        detected_language=tr.detected_language,
        confidence_avg=tr.confidence_avg,
        full_text=tr.full_text,
        warnings=tr.warnings or [],
        segments=[TranscriptSegmentOut.model_validate(s) for s in segs],
    )


@router.get("/media/{media_id}/scenes", response_model=List[SceneOut])
def get_media_scenes(
    media_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    media = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
    if not media:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    verify_workspace_access(media.workspace_id, user, db)
    rows = db.query(Scene).filter(Scene.media_asset_id == media.id).order_by(Scene.idx.asc()).all()
    return [SceneOut.model_validate(s) for s in rows]


@router.get("/projects/{project_id}/candidates", response_model=List[ClipCandidateOut])
def list_clip_candidates(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    rows = (
        db.query(ClipCandidate)
        .filter(ClipCandidate.project_id == project.id)
        .order_by(ClipCandidate.estimated_score.desc())
        .all()
    )
    return [ClipCandidateOut.model_validate(c) for c in rows]


@router.post("/candidates/{candidate_id}/select")
def select_candidate_as_clip(
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cand = db.query(ClipCandidate).filter(ClipCandidate.id == candidate_id).first()
    if not cand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    project = get_authorized_project(cand.project_id, user, db)

    # Check if already promoted to an editable Clip
    existing = db.query(Clip).filter(Clip.candidate_id == cand.id).first()
    if existing:
        return {"clip_id": existing.id, "candidate_status": cand.status}

    # Build initial captions strictly scoped inside [cand.start_ms, cand.end_ms]
    tr = db.query(Transcript).filter(Transcript.media_asset_id == cand.media_asset_id).first()
    captions = []
    if tr:
        segs = (
            db.query(TranscriptSegment)
            .filter(
                TranscriptSegment.transcript_id == tr.id,
                TranscriptSegment.end_ms > cand.start_ms,
                TranscriptSegment.start_ms < cand.end_ms,
            )
            .order_by(TranscriptSegment.idx.asc())
            .all()
        )
        for seg in segs:
            rel_start = max(0, seg.start_ms - cand.start_ms)
            rel_end = min(cand.end_ms - cand.start_ms, seg.end_ms - cand.start_ms)
            if rel_end > rel_start:
                captions.append(
                    {
                        "id": seg.id,
                        "start_ms": rel_start,
                        "end_ms": rel_end,
                        "text": seg.text,
                    }
                )

    # Resolve subject center from overlapping detected scenes for smart 9:16 crop
    crop_x = 0.5
    crop_y = 0.45
    reframe_method = "center_fallback"
    if cand.source_scene_ids:
        sc = db.query(Scene).filter(Scene.id == cand.source_scene_ids[0]).first()
        if sc and sc.subject_track_json:
            crop_x = float(sc.subject_track_json.get("cx", 0.5))
            crop_y = float(sc.subject_track_json.get("cy", 0.45))
            reframe_method = str(sc.subject_track_json.get("method", "center_fallback"))

    clip = Clip(
        project_id=project.id,
        media_asset_id=cand.media_asset_id,
        candidate_id=cand.id,
        owner_id=user.id,
        title=cand.title,
        start_ms=cand.start_ms,
        end_ms=cand.end_ms,
        aspect_ratio="9:16",
        crop_config={
            "mode": "smart" if reframe_method != "center_fallback" else "manual",
            "center_x": crop_x,
            "center_y": crop_y,
            "method": reframe_method,
        },
        captions_json=captions,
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
        status="draft",
    )
    cand.status = "selected"
    db.add(clip)
    db.flush()

    edl = {
        "title": clip.title,
        "start_ms": clip.start_ms,
        "end_ms": clip.end_ms,
        "aspect_ratio": clip.aspect_ratio,
        "crop_config": clip.crop_config,
        "captions_json": clip.captions_json,
        "caption_style_json": clip.caption_style_json,
        "overlays_json": clip.overlays_json,
        "audio_config_json": clip.audio_config_json,
    }
    db.add(
        EditVersion(
            clip_id=clip.id,
            version_number=1,
            edl_json=edl,
            summary="Created clip from AI highlight candidate",
            created_by=user.id,
        )
    )
    db.commit()
    db.refresh(clip)
    return {"clip_id": clip.id, "candidate_status": cand.status}


@router.post("/candidates/{candidate_id}/dismiss")
def dismiss_candidate(
    candidate_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cand = db.query(ClipCandidate).filter(ClipCandidate.id == candidate_id).first()
    if not cand:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
    get_authorized_project(cand.project_id, user, db)
    cand.status = "dismissed"
    db.commit()
    return {"id": cand.id, "status": cand.status}

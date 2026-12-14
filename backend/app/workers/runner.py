"""Persistent DB-backed background worker executing media, AI, render, and publish jobs."""

from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
import tempfile
import threading
import time
from typing import Callable, Dict, Optional

from app.core.config import get_settings
from app.core.database import session_scope
from app.core.security import utcnow
from app.models.entities import (
    Clip,
    ClipCandidate,
    Job,
    MediaAsset,
    MediaProbe,
    RenderAsset,
    RenderJob,
    Scene,
    Transcript,
    TranscriptSegment,
    Workspace,
)
from app.services.ai_engine.audio import compute_rms_timeline, extract_mono_wav
from app.services.ai_engine.highlight_ranker import generate_highlight_candidates
from app.services.ai_engine.renderer import render_clip_with_ffmpeg
from app.services.ai_engine.scene_detector import detect_scenes_and_subjects
from app.services.ai_engine.transcriber import transcribe_audio_file
from app.services.media_probe import (
    MediaValidationError,
    generate_preview_proxy,
    generate_thumbnail,
    probe_media_file,
)
from app.services.storage import get_storage_service
from app.services.url_import import (
    download_direct_media_with_redirect_checks,
    download_youtube_permitted,
    resolve_url_adapter,
)
from app.services.usage import record_usage_entry

logger = logging.getLogger("clipforge.worker")
_executor_lock = threading.Lock()
_executor: Optional[ThreadPoolExecutor] = None
_scheduler_stop = threading.Event()
_scheduler_thread: Optional[threading.Thread] = None


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _executor_lock:
        if _executor is None:
            workers = max(1, min(8, get_settings().WORKER_MAX_CONCURRENCY))
            _executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="cf-worker")
        return _executor


class JobCancelledError(RuntimeError):
    """Raised when a job receives a cancellation signal."""


def _update_job(
    job_id: str,
    *,
    status: Optional[str] = None,
    stage: Optional[str] = None,
    progress: Optional[int] = None,
    result_json: Optional[dict] = None,
    error_message: Optional[str] = None,
) -> bool:
    """Update job row cleanly and return whether cancellation has been requested."""
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return True
        if job.cancel_requested:
            job.status = "cancelled"
            job.stage = "cancelled"
            job.completed_at = utcnow()
            return True
        if status is not None:
            job.status = status
            if status == "processing" and job.started_at is None:
                job.started_at = utcnow()
            if status in ("succeeded", "failed", "cancelled"):
                job.completed_at = utcnow()
        if stage is not None:
            job.stage = stage
        if progress is not None:
            job.progress = max(0, min(100, progress))
        if result_json is not None:
            job.result_json = result_json
        if error_message is not None:
            job.error_message = error_message
        return bool(job.cancel_requested)


def _check_cancelled(job_id: str) -> None:
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if job and job.cancel_requested:
            raise JobCancelledError("Cancelled by user")


def _run_media_probe_job(job_id: str) -> None:
    storage = get_storage_service()
    settings = get_settings()
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        media = db.query(MediaAsset).filter(MediaAsset.id == job.resource_id).first()
        if not media:
            raise ValueError("MediaAsset not found")
        media.status = "probing"
        media_id = media.id
        workspace_id = media.workspace_id
        user_id = media.owner_id
        source_type = media.source_type
        source_url = media.source_url
        storage_key = media.storage_key

    _update_job(job_id, status="processing", stage="validating_source", progress=10)
    _check_cancelled(job_id)

    if source_type == "url_import" and source_url and not storage.exists(storage_key):
        _update_job(job_id, stage="downloading_permitted_source", progress=22)
        plan = resolve_url_adapter(source_url)
        with storage.stage_output_path(storage_key) as dest_path:
            if plan.adapter == "direct_media":
                content_type, size_bytes = download_direct_media_with_redirect_checks(
                    plan.normalized_url,
                    dest_path,
                    max_bytes=settings.url_import_max_bytes,
                )
                with session_scope() as db:
                    m = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
                    if m:
                        m.mime_type = content_type
                        m.size_bytes = size_bytes
            elif plan.adapter == "youtube":
                with tempfile.TemporaryDirectory(prefix=f"yt_{media_id}_") as yt_tmp:
                    downloaded = download_youtube_permitted(
                        plan.normalized_url,
                        Path(yt_tmp),
                        max_bytes=settings.url_import_max_bytes,
                    )
                    downloaded.replace(dest_path)
                with session_scope() as db:
                    m = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
                    if m:
                        m.size_bytes = dest_path.stat().st_size
                        m.mime_type = "video/mp4"

    _check_cancelled(job_id)
    _update_job(job_id, stage="probing_streams", progress=45)
    thumb_key = storage.build_key(workspace_id, "thumbnails", f"{media_id}.jpg")
    proxy_key: Optional[str] = None
    thumb_ok = False

    with storage.open_local_copy(storage_key) as local_src:
        try:
            probe = probe_media_file(local_src)
        except MediaValidationError as exc:
            with session_scope() as db:
                m = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
                if m:
                    m.status = "failed"
                    m.error_message = str(exc)
            raise

        _check_cancelled(job_id)
        _update_job(job_id, stage="generating_thumbnail", progress=70)
        seek_sec = min(2.0, max(0.0, (probe.duration_ms / 1000.0) * 0.2))
        with storage.stage_output_path(thumb_key) as thumb_path:
            thumb_ok = generate_thumbnail(local_src, thumb_path, seek_seconds=seek_sec)

        needs_proxy = (probe.video_codec not in ("h264", "vp9", "vp8")) or probe.width > 1920
        if needs_proxy:
            _update_job(job_id, stage="generating_preview_proxy", progress=85)
            candidate_proxy_key = storage.build_key(workspace_id, "proxies", f"{media_id}_proxy.mp4")
            with storage.stage_output_path(candidate_proxy_key) as proxy_path:
                if generate_preview_proxy(local_src, proxy_path):
                    proxy_key = candidate_proxy_key

        actual_size = local_src.stat().st_size

    with session_scope() as db:
        m = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
        if m:
            m.status = "ready"
            m.error_message = None
            m.size_bytes = actual_size
            if thumb_ok:
                m.thumbnail_storage_key = thumb_key
            if proxy_key:
                m.proxy_storage_key = proxy_key

            existing_probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == media_id).first()
            if existing_probe:
                db.delete(existing_probe)
                db.flush()
            db.add(
                MediaProbe(
                    media_asset_id=media_id,
                    duration_ms=probe.duration_ms,
                    width=probe.width,
                    height=probe.height,
                    fps=probe.fps,
                    video_codec=probe.video_codec,
                    audio_codec=probe.audio_codec,
                    has_audio=probe.has_audio,
                    rotation=probe.rotation,
                    bitrate=probe.bitrate,
                    raw_probe_json=probe.raw_json,
                )
            )
            record_usage_entry(
                db,
                workspace_id=workspace_id,
                user_id=user_id,
                event_type="media_ingested",
                resource_id=media_id,
                quantity=round(m.size_bytes / (1024 * 1024), 4),
                unit="mb",
            )

    _update_job(
        job_id,
        status="succeeded",
        stage="ready",
        progress=100,
        result_json={
            "media_asset_id": media_id,
            "duration_ms": probe.duration_ms,
            "width": probe.width,
            "height": probe.height,
        },
    )


def _run_ai_analysis_job(job_id: str) -> None:
    storage = get_storage_service()
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        payload = job.payload_json or {}
        media = db.query(MediaAsset).filter(MediaAsset.id == job.resource_id).first()
        if not media:
            raise ValueError("MediaAsset not found")
        probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == media.id).first()
        if not probe:
            raise ValueError("Media must be probed before AI analysis")
        media_id = media.id
        project_id = media.project_id
        workspace_id = media.workspace_id
        user_id = job.user_id
        storage_key = media.storage_key
        duration_ms = probe.duration_ms
        has_audio = probe.has_audio

    language = str(payload.get("language", "auto"))
    target_duration_sec = int(payload.get("target_duration_sec", 30))
    max_clips = int(payload.get("max_clips", 4))
    topic_focus = payload.get("topic_focus")
    tone = str(payload.get("tone", "informative"))

    _update_job(job_id, status="processing", stage="extracting_audio", progress=15)
    _check_cancelled(job_id)

    with storage.open_local_copy(storage_key) as source_path:
        with tempfile.TemporaryDirectory(prefix="cf_wav_") as wav_tmp:
            wav_path = Path(wav_tmp) / f"{media_id}.wav"
            audio_extracted = False
            rms_timeline = []
            if has_audio:
                audio_extracted = extract_mono_wav(source_path, wav_path)
                if audio_extracted:
                    rms_timeline = compute_rms_timeline(wav_path)

            _check_cancelled(job_id)
            _update_job(job_id, stage="transcribing_speech", progress=40)
            transcript_res = transcribe_audio_file(
                wav_path if audio_extracted else None,
                has_audio=audio_extracted,
                language_hint=language,
            )

        _check_cancelled(job_id)
        _update_job(job_id, stage="detecting_scenes_and_subjects", progress=68)
        detected_scenes = detect_scenes_and_subjects(source_path, duration_ms=duration_ms)

    _check_cancelled(job_id)
    _update_job(job_id, stage="discovering_highlights", progress=84)

    with session_scope() as db:
        # Clear prior analysis artifacts for idempotent re-analysis
        db.query(ClipCandidate).filter(ClipCandidate.media_asset_id == media_id).delete()
        db.query(Scene).filter(Scene.media_asset_id == media_id).delete()
        db.query(Transcript).filter(Transcript.media_asset_id == media_id).delete()
        db.flush()

        transcript_row = Transcript(
            media_asset_id=media_id,
            project_id=project_id,
            provider=transcript_res.provider,
            model_name=transcript_res.model_name,
            language=transcript_res.language,
            detected_language=transcript_res.detected_language,
            confidence_avg=transcript_res.confidence_avg,
            full_text=transcript_res.full_text,
            warnings=transcript_res.warnings,
        )
        db.add(transcript_row)
        db.flush()

        for seg in transcript_res.segments:
            db.add(
                TranscriptSegment(
                    transcript_id=transcript_row.id,
                    idx=seg.idx,
                    start_ms=seg.start_ms,
                    end_ms=seg.end_ms,
                    text=seg.text,
                    speaker_label=seg.speaker_label,
                    confidence=seg.confidence,
                    words_json=seg.words,
                )
            )

        scene_pairs = []
        for sc in detected_scenes:
            sc_row = Scene(
                media_asset_id=media_id,
                idx=sc.idx,
                start_ms=sc.start_ms,
                end_ms=sc.end_ms,
                score=sc.score,
                subject_track_json=sc.subject_track,
            )
            db.add(sc_row)
            db.flush()
            scene_pairs.append((sc_row.id, sc))

        proposals = generate_highlight_candidates(
            duration_ms=duration_ms,
            segments=transcript_res.segments,
            scenes=scene_pairs,
            rms_timeline=rms_timeline,
            language=transcript_res.language,
            target_duration_sec=target_duration_sec,
            max_clips=max_clips,
            topic_focus=topic_focus,
            tone=tone,
        )

        candidate_ids = []
        for prop in proposals:
            cand = ClipCandidate(
                project_id=project_id,
                media_asset_id=media_id,
                start_ms=prop.start_ms,
                end_ms=prop.end_ms,
                title=prop.title,
                hook_text=prop.hook_text,
                transcript_excerpt=prop.transcript_excerpt,
                language=prop.language,
                topic_tags=prop.topic_tags,
                reason=prop.reason,
                estimated_score=prop.estimated_score,
                score_explanation=prop.score_explanation,
                source_scene_ids=prop.source_scene_ids,
                warnings=prop.warnings,
                status="suggested",
            )
            db.add(cand)
            db.flush()
            candidate_ids.append(cand.id)

        minutes_processed = round(max(0.1, duration_ms / 60000.0), 3)
        record_usage_entry(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            event_type="ai_analysis_minutes",
            resource_id=media_id,
            quantity=minutes_processed,
            unit="minutes",
            estimated_cost_usd=round(minutes_processed * 0.015, 4),
            metadata={"provider": transcript_res.provider},
        )

    _update_job(
        job_id,
        status="succeeded",
        stage="completed",
        progress=100,
        result_json={
            "transcript_id": transcript_row.id,
            "segment_count": len(transcript_res.segments),
            "scene_count": len(scene_pairs),
            "candidate_count": len(candidate_ids),
            "provider": transcript_res.provider,
        },
    )


def _run_render_clip_job(job_id: str) -> None:
    storage = get_storage_service()
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        rjob = db.query(RenderJob).filter(RenderJob.id == job.resource_id).first()
        if not rjob:
            raise ValueError("RenderJob not found")
        clip = db.query(Clip).filter(Clip.id == rjob.clip_id).first()
        if not clip:
            raise ValueError("Clip not found")
        media = db.query(MediaAsset).filter(MediaAsset.id == clip.media_asset_id).first()
        probe = db.query(MediaProbe).filter(MediaProbe.media_asset_id == clip.media_asset_id).first()
        if not media or not probe:
            raise ValueError("Source media or probe missing")

        rjob.status = "processing"
        rjob.stage_message = "Preparing FFmpeg pipeline"
        rjob.progress = 5
        clip.status = "rendering"

        render_job_id = rjob.id
        clip_id = clip.id
        project_id = clip.project_id
        workspace_id = rjob.workspace_id
        user_id = rjob.owner_id
        preset_name = rjob.preset_name
        media_storage_key = media.storage_key
        clip_start_ms = clip.start_ms
        clip_end_ms = clip.end_ms
        aspect_ratio = clip.aspect_ratio
        crop_config = dict(clip.crop_config or {})
        captions = list(clip.captions_json or [])
        caption_style = dict(clip.caption_style_json or {})
        overlays = list(clip.overlays_json or [])
        audio_config = dict(clip.audio_config_json or {})

    _update_job(job_id, status="processing", stage="rendering_ffmpeg", progress=10)

    out_key = storage.build_key(workspace_id, "renders", f"clip_{clip_id}.mp4")
    thumb_key = storage.build_key(workspace_id, "render_thumbs", f"clip_{clip_id}.jpg")

    def _on_progress(pct: int) -> None:
        with session_scope() as db_p:
            rj = db_p.query(RenderJob).filter(RenderJob.id == render_job_id).first()
            jb = db_p.query(Job).filter(Job.id == job_id).first()
            if rj:
                rj.progress = pct
                rj.stage_message = f"Rendering frames ({pct}%)"
            if jb:
                jb.progress = pct
                jb.stage = "rendering_ffmpeg"

    def _is_cancelled() -> bool:
        with session_scope() as db_c:
            jb = db_c.query(Job).filter(Job.id == job_id).first()
            return bool(jb and jb.cancel_requested)

    try:
        with (
            storage.open_local_copy(media_storage_key) as source_path,
            storage.stage_output_path(out_key) as out_path,
            storage.stage_output_path(thumb_key) as thumb_path,
        ):
            source_probe_obj = probe_media_file(source_path)
            rendered = render_clip_with_ffmpeg(
                source_path=source_path,
                source_probe=source_probe_obj,
                output_path=out_path,
                thumbnail_path=thumb_path,
                start_ms=clip_start_ms,
                end_ms=clip_end_ms,
                aspect_ratio=aspect_ratio,
                crop_config=crop_config,
                captions=captions,
                caption_style=caption_style,
                overlays=overlays,
                audio_config=audio_config,
                preset_name=preset_name,
                progress_callback=_on_progress,
                cancel_check=_is_cancelled,
            )
            checksum = storage.sha256_path(out_path)
            size_bytes = out_path.stat().st_size
            has_thumb = rendered.thumbnail_path is not None and thumb_path.is_file()
    except Exception as exc:
        with session_scope() as db_err:
            rj = db_err.query(RenderJob).filter(RenderJob.id == render_job_id).first()
            cl = db_err.query(Clip).filter(Clip.id == clip_id).first()
            if rj:
                rj.status = "failed"
                rj.stage_message = "Render failed"
                rj.error_message = str(exc)[:600]
            if cl:
                cl.status = "failed"
        raise

    with session_scope() as db:
        asset = RenderAsset(
            clip_id=clip_id,
            project_id=project_id,
            workspace_id=workspace_id,
            storage_key=out_key,
            thumbnail_storage_key=thumb_key if has_thumb else None,
            format="mp4",
            width=rendered.width,
            height=rendered.height,
            duration_ms=rendered.probe.duration_ms,
            size_bytes=size_bytes,
            checksum_sha256=checksum,
            probe_verified=True,
        )
        db.add(asset)
        db.flush()

        rj = db.query(RenderJob).filter(RenderJob.id == render_job_id).first()
        cl = db.query(Clip).filter(Clip.id == clip_id).first()
        if rj:
            rj.status = "succeeded"
            rj.progress = 100
            rj.stage_message = "Validated MP4 output ready"
            rj.resolution = f"{rendered.width}x{rendered.height}"
            rj.output_asset_id = asset.id
        if cl:
            cl.status = "rendered"

        record_usage_entry(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            event_type="render_completed",
            resource_id=asset.id,
            quantity=1.0,
            unit="renders",
            estimated_cost_usd=0.01,
            metadata={"resolution": f"{rendered.width}x{rendered.height}", "duration_ms": rendered.probe.duration_ms},
        )
        asset_id = asset.id

    _update_job(
        job_id,
        status="succeeded",
        stage="completed",
        progress=100,
        result_json={"render_asset_id": asset_id, "checksum": checksum},
    )


_JOB_HANDLERS: Dict[str, Callable[[str], None]] = {
    "media_probe": _run_media_probe_job,
    "analyze_clips": _run_ai_analysis_job,
    "render_clip": _run_render_clip_job,
}


def register_job_handler(job_type: str, handler: Callable[[str], None]) -> None:
    """Register additional asynchronous job handlers (render, publish)."""
    _JOB_HANDLERS[job_type] = handler


def execute_job_sync(job_id: str) -> None:
    """Execute a persisted job synchronously in the calling thread with error/retry tracking."""
    with session_scope() as db:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        if job.status in ("succeeded", "cancelled"):
            return
        job_type = job.job_type

    handler = _JOB_HANDLERS.get(job_type)
    if not handler:
        _update_job(
            job_id,
            status="failed",
            stage="error",
            error_message=f"No worker handler registered for job_type={job_type}",
        )
        return

    try:
        handler(job_id)
    except JobCancelledError:
        _update_job(job_id, status="cancelled", stage="cancelled")
    except Exception as exc:
        logger.exception("Worker job %s (%s) failed: %s", job_id, job_type, exc)
        _update_job(
            job_id,
            status="failed",
            stage="failed",
            error_message=str(exc)[:600],
        )


def enqueue_job(job_id: str) -> None:
    """Queue a job via Redis/Cloud DB worker, or inline ThreadPool in single-node mode."""
    settings = get_settings()
    _update_job(job_id, status="queued", stage="queued", progress=2)
    if settings.ENVIRONMENT == "test":
        execute_job_sync(job_id)
        return
    if settings.REDIS_URL and not settings.WORKER_INLINE_FALLBACK:
        try:
            import redis

            r = redis.from_url(settings.REDIS_URL)
            r.rpush("clipforge:jobs", job_id)
            return
        except Exception as exc:
            logger.warning("Redis enqueue failed (%s); falling back to DB poll queue.", exc)
    if settings.WORKER_INLINE_FALLBACK:
        _get_executor().submit(execute_job_sync, job_id)


def start_inline_scheduler() -> None:
    """Start lightweight scheduled-post checker for single-node free web deployments."""
    global _scheduler_thread
    settings = get_settings()
    if settings.ENVIRONMENT == "test" or not settings.WORKER_INLINE_FALLBACK:
        return
    if _scheduler_thread is not None and _scheduler_thread.is_alive():
        return
    _scheduler_stop.clear()

    def _poll() -> None:
        while not _scheduler_stop.wait(30.0):
            try:
                _enqueue_due_scheduled_posts()
                with session_scope() as db:
                    due_jobs = (
                        db.query(Job.id)
                        .filter(Job.job_type == "publish_post", Job.stage == "scheduled_due", Job.status == "queued")
                        .limit(5)
                        .all()
                    )
                    due_ids = [row[0] for row in due_jobs]
                for jid in due_ids:
                    _get_executor().submit(execute_job_sync, jid)
            except Exception as exc:
                logger.warning("Inline scheduler check skipped: %s", exc)

    _scheduler_thread = threading.Thread(target=_poll, name="cf-inline-sched", daemon=True)
    _scheduler_thread.start()


def stop_inline_scheduler() -> None:
    """Signal the inline scheduler thread to exit cleanly on shutdown."""
    _scheduler_stop.set()


def _enqueue_due_scheduled_posts() -> None:
    """Promote scheduled social posts whose scheduled_for timestamp has arrived."""
    from app.models.entities import PublishJob

    now = utcnow()
    with session_scope() as db:
        due = (
            db.query(PublishJob)
            .filter(
                PublishJob.status == "queued",
                PublishJob.scheduled_for.isnot(None),
                PublishJob.scheduled_for <= now,
            )
            .limit(10)
            .all()
        )
        for pjob in due:
            existing = db.query(Job).filter(
                Job.job_type == "publish_post",
                Job.resource_id == pjob.id,
            ).first()
            if not existing:
                db.add(
                    Job(
                        workspace_id=pjob.workspace_id,
                        user_id=pjob.owner_id,
                        job_type="publish_post",
                        resource_id=pjob.id,
                        idempotency_key=f"sched_{pjob.id}",
                        status="queued",
                        stage="scheduled_due",
                        progress=2,
                    )
                )


def run_worker_loop(poll_interval: float = 1.5) -> None:
    """Standalone CLI worker loop consuming jobs from Redis + PostgreSQL/SQLite."""
    # Ensure publish_post handler is registered in standalone worker processes
    import app.api.v1.publishing  # noqa: F401

    settings = get_settings()
    redis_client = None
    if settings.REDIS_URL:
        try:
            import redis

            redis_client = redis.from_url(settings.REDIS_URL)
            redis_client.ping()
            logger.info("Connected standalone worker to Redis queue.")
        except Exception as exc:
            logger.warning("Redis unavailable (%s); using DB polling.", exc)
            redis_client = None

    logger.info("ClipForge AI standalone background worker started.")
    while True:
        _enqueue_due_scheduled_posts()

        if redis_client is not None:
            try:
                item = redis_client.blpop("clipforge:jobs", timeout=2)
                if item:
                    _, raw_id = item
                    jid = raw_id.decode("utf-8") if isinstance(raw_id, bytes) else str(raw_id)
                    execute_job_sync(jid)
                    continue
            except Exception as exc:
                logger.warning("Redis pop error (%s); polling DB.", exc)

        queued_ids = []
        with session_scope() as db:
            rows = (
                db.query(Job)
                .filter(Job.status.in_(["created", "queued"]))
                .order_by(Job.created_at.asc())
                .limit(5)
                .all()
            )
            queued_ids = [r.id for r in rows]
        for jid in queued_ids:
            execute_job_sync(jid)
        time.sleep(poll_interval)


if __name__ == "__main__":
    run_worker_loop()

"""Analytics (verified API metrics only), usage ledger, CSV export, and admin ops."""

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_admin,
    get_current_user,
    get_user_default_workspace,
    verify_workspace_access,
)
from app.core.database import get_db
from app.core.security import decrypt_secret, utcnow
from app.models.entities import (
    AuditEvent,
    Clip,
    Job,
    MediaAsset,
    Project,
    PublishedPost,
    PublishJob,
    RenderAsset,
    SocialConnection,
    UsageLedgerEntry,
    User,
)
from app.services.social.adapters import get_social_adapter
from app.services.usage import get_workspace_usage_summary

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def get_analytics_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    usage = get_workspace_usage_summary(ws, db)

    projects_count = db.query(func.count(Project.id)).filter(Project.workspace_id == ws.id).scalar() or 0
    media_count = db.query(func.count(MediaAsset.id)).filter(MediaAsset.workspace_id == ws.id).scalar() or 0
    clips_count = (
        db.query(func.count(Clip.id))
        .join(Project, Project.id == Clip.project_id)
        .filter(Project.workspace_id == ws.id)
        .scalar()
        or 0
    )
    renders_count = db.query(func.count(RenderAsset.id)).filter(RenderAsset.workspace_id == ws.id).scalar() or 0

    posts = (
        db.query(PublishedPost)
        .filter(PublishedPost.workspace_id == ws.id)
        .order_by(PublishedPost.published_at.desc())
        .limit(50)
        .all()
    )

    return {
        "workspace": {
            "id": ws.id,
            "name": ws.name,
            "plan_tier": ws.plan_tier,
        },
        "usage": usage,
        "totals": {
            "projects": int(projects_count),
            "media_assets": int(media_count),
            "clips": int(clips_count),
            "renders": int(renders_count),
            "published_posts": len(posts),
        },
        "published_posts": [
            {
                "id": p.id,
                "platform": p.platform,
                "platform_post_id": p.platform_post_id,
                "canonical_url": p.canonical_url,
                "metrics_json": p.metrics_json or {},
                "metrics_updated_at": p.metrics_updated_at,
                "published_at": p.published_at,
            }
            for p in posts
        ],
    }


@router.post("/posts/{published_post_id}/sync")
def sync_post_metrics(
    published_post_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    post = db.query(PublishedPost).filter(PublishedPost.id == published_post_id).first()
    if not post:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Published post not found")
    verify_workspace_access(post.workspace_id, user, db)

    pjob = db.query(PublishJob).filter(PublishJob.id == post.publish_job_id).first()
    conn = (
        db.query(SocialConnection).filter(SocialConnection.id == pjob.social_connection_id).first()
        if pjob
        else None
    )
    if not conn:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Social connection unavailable")

    adapter = get_social_adapter(post.platform)
    try:
        metrics = adapter.fetch_post_metrics(
            access_token=decrypt_secret(conn.encrypted_access_token),
            platform_post_id=post.platform_post_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Platform metrics fetch failed: {exc}")

    post.metrics_json = metrics
    post.metrics_updated_at = utcnow()
    db.commit()
    db.refresh(post)
    return {
        "id": post.id,
        "platform": post.platform,
        "metrics_json": post.metrics_json,
        "metrics_updated_at": post.metrics_updated_at,
    }


@router.get("/usage-ledger")
def get_usage_ledger(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    rows = (
        db.query(UsageLedgerEntry)
        .filter(UsageLedgerEntry.workspace_id == ws.id)
        .order_by(UsageLedgerEntry.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "quantity": r.quantity,
            "unit": r.unit,
            "estimated_cost_usd": r.estimated_cost_usd,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/usage-ledger/export")
def export_usage_ledger_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = get_user_default_workspace(user, db)
    rows = (
        db.query(UsageLedgerEntry)
        .filter(UsageLedgerEntry.workspace_id == ws.id)
        .order_by(UsageLedgerEntry.created_at.desc())
        .limit(500)
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "event_type", "quantity", "unit", "estimated_cost_usd", "created_at"])
    for r in rows:
        writer.writerow([r.id, r.event_type, r.quantity, r.unit, r.estimated_cost_usd, r.created_at.isoformat()])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=clipforge-usage-ledger.csv"},
    )


@router.get("/admin/ops")
def admin_operations_summary(
    _admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    failed_jobs = (
        db.query(Job)
        .filter(Job.status == "failed")
        .order_by(Job.updated_at.desc())
        .limit(25)
        .all()
    )
    recent_audit = db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(50).all()
    return {
        "failed_jobs": [
            {
                "id": j.id,
                "job_type": j.job_type,
                "error_message": j.error_message,
                "updated_at": j.updated_at,
            }
            for j in failed_jobs
        ],
        "audit_events": [
            {
                "id": a.id,
                "action": a.action,
                "resource_type": a.resource_type,
                "created_at": a.created_at,
            }
            for a in recent_audit
        ],
    }

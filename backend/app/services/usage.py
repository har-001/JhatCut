"""Server-side usage ledger tracking and workspace quota enforcement."""

from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.entities import MediaAsset, RenderAsset, UsageLedgerEntry, Workspace


def get_workspace_usage_summary(workspace: Workspace, db: Session) -> Dict[str, float]:
    """Compute real storage bytes and current calendar month processed minutes."""
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)

    media_bytes = (
        db.query(func.coalesce(func.sum(MediaAsset.size_bytes), 0))
        .filter(MediaAsset.workspace_id == workspace.id)
        .scalar()
        or 0
    )
    render_bytes = (
        db.query(func.coalesce(func.sum(RenderAsset.size_bytes), 0))
        .filter(RenderAsset.workspace_id == workspace.id)
        .scalar()
        or 0
    )
    minutes_used = (
        db.query(func.coalesce(func.sum(UsageLedgerEntry.quantity), 0.0))
        .filter(
            UsageLedgerEntry.workspace_id == workspace.id,
            UsageLedgerEntry.unit == "minutes",
            UsageLedgerEntry.created_at >= month_start,
        )
        .scalar()
        or 0.0
    )
    renders_count = (
        db.query(func.count(UsageLedgerEntry.id))
        .filter(
            UsageLedgerEntry.workspace_id == workspace.id,
            UsageLedgerEntry.event_type == "render_completed",
            UsageLedgerEntry.created_at >= month_start,
        )
        .scalar()
        or 0
    )

    storage_used_mb = round((media_bytes + render_bytes) / (1024 * 1024), 2)
    return {
        "storage_used_bytes": int(media_bytes + render_bytes),
        "storage_used_mb": storage_used_mb,
        "storage_limit_mb": float(workspace.storage_limit_mb),
        "minutes_used": round(float(minutes_used), 2),
        "monthly_minutes_limit": float(workspace.monthly_minutes_limit),
        "renders_this_month": int(renders_count),
    }


def enforce_storage_quota(workspace: Workspace, incoming_bytes: int, db: Session) -> None:
    """Reject uploads that would exceed workspace storage allowance."""
    summary = get_workspace_usage_summary(workspace, db)
    limit_bytes = workspace.storage_limit_mb * 1024 * 1024
    if summary["storage_used_bytes"] + incoming_bytes > limit_bytes:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Workspace storage quota exceeded ({summary['storage_used_mb']} MB / "
                f"{workspace.storage_limit_mb} MB). Delete unused assets or upgrade plan."
            ),
        )


def enforce_minutes_quota(workspace: Workspace, required_minutes: float, db: Session) -> None:
    """Reject AI analysis when workspace monthly processing minutes are exhausted."""
    summary = get_workspace_usage_summary(workspace, db)
    if summary["minutes_used"] + required_minutes > workspace.monthly_minutes_limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Monthly processing minutes quota exceeded ({summary['minutes_used']} / "
                f"{workspace.monthly_minutes_limit} mins)."
            ),
        )


def record_usage_entry(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    event_type: str,
    quantity: float,
    unit: str,
    resource_id: Optional[str] = None,
    estimated_cost_usd: float = 0.0,
    metadata: Optional[dict] = None,
) -> UsageLedgerEntry:
    entry = UsageLedgerEntry(
        workspace_id=workspace_id,
        user_id=user_id,
        event_type=event_type,
        resource_id=resource_id,
        quantity=quantity,
        unit=unit,
        estimated_cost_usd=estimated_cost_usd,
        metadata_json=metadata or {},
    )
    db.add(entry)
    db.flush()
    return entry

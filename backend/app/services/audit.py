"""Audit logging helper recording security-relevant mutations."""

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.entities import AuditEvent


def record_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user_id: Optional[str] = None,
    workspace_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> AuditEvent:
    """Persist a structured audit log event without storing raw secrets."""
    event = AuditEvent(
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        user_id=user_id,
        workspace_id=workspace_id,
        ip_address=ip_address,
        metadata_json=metadata or {},
    )
    db.add(event)
    db.flush()
    return event

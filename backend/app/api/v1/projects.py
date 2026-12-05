"""Project management endpoints scoped strictly to authenticated workspace ownership."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import (
    get_authorized_project,
    get_client_ip,
    get_current_user,
    get_user_default_workspace,
)
from app.core.database import get_db
from app.models.entities import (
    BrandKit,
    Clip,
    ClipCandidate,
    Job,
    MediaAsset,
    Project,
    RenderAsset,
    User,
)
from app.schemas.projects import ProjectCreate, ProjectOut, ProjectUpdate
from app.services.audit import record_audit_event
from app.services.storage import get_storage_service

router = APIRouter(prefix="/projects", tags=["projects"])


def _serialize_project(project: Project, user_id: str, db: Session) -> ProjectOut:
    storage = get_storage_service()
    media_count = db.query(func.count(MediaAsset.id)).filter(MediaAsset.project_id == project.id).scalar() or 0
    candidate_count = db.query(func.count(ClipCandidate.id)).filter(ClipCandidate.project_id == project.id).scalar() or 0
    clip_count = db.query(func.count(Clip.id)).filter(Clip.project_id == project.id).scalar() or 0
    render_count = db.query(func.count(RenderAsset.id)).filter(RenderAsset.project_id == project.id).scalar() or 0

    first_media = (
        db.query(MediaAsset)
        .filter(MediaAsset.project_id == project.id, MediaAsset.thumbnail_storage_key.isnot(None))
        .order_by(MediaAsset.created_at.desc())
        .first()
    )
    thumb_url = None
    if first_media and first_media.thumbnail_storage_key:
        thumb_url = storage.create_signed_url(first_media.thumbnail_storage_key, user_id=user_id)

    latest_job = (
        db.query(Job)
        .filter(Job.workspace_id == project.workspace_id)
        .order_by(Job.created_at.desc())
        .first()
    )

    return ProjectOut(
        id=project.id,
        workspace_id=project.workspace_id,
        owner_id=project.owner_id,
        title=project.title,
        description=project.description,
        status=project.status,
        default_language=project.default_language,
        target_platforms=project.target_platforms or [],
        brand_kit_id=project.brand_kit_id,
        created_at=project.created_at,
        updated_at=project.updated_at,
        media_count=media_count,
        candidate_count=candidate_count,
        clip_count=clip_count,
        render_count=render_count,
        thumbnail_url=thumb_url,
        latest_job_status=latest_job.status if latest_job else None,
    )


@router.get("", response_model=List[ProjectOut])
def list_projects(
    status_filter: str = Query(default="active", alias="status", pattern="^(active|archived|all)$"),
    q: Optional[str] = Query(default=None, max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = get_user_default_workspace(user, db)
    query = db.query(Project).filter(Project.workspace_id == ws.id)
    if status_filter != "all":
        query = query.filter(Project.status == status_filter)
    if q:
        like_term = f"%{q.strip()}%"
        query = query.filter(Project.title.ilike(like_term))
    projects = query.order_by(Project.updated_at.desc()).all()
    return [_serialize_project(p, user.id, db) for p in projects]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws = get_user_default_workspace(user, db)
    brand_kit_id = payload.brand_kit_id
    if brand_kit_id:
        kit = db.query(BrandKit).filter(BrandKit.id == brand_kit_id, BrandKit.workspace_id == ws.id).first()
        if not kit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand kit not found")
    else:
        default_kit = (
            db.query(BrandKit)
            .filter(BrandKit.workspace_id == ws.id, BrandKit.is_default.is_(True))
            .first()
        )
        brand_kit_id = default_kit.id if default_kit else None

    project = Project(
        workspace_id=ws.id,
        owner_id=user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        default_language=payload.default_language,
        target_platforms=payload.target_platforms,
        brand_kit_id=brand_kit_id,
    )
    db.add(project)
    db.flush()
    record_audit_event(
        db,
        action="project.created",
        resource_type="project",
        resource_id=project.id,
        user_id=user.id,
        workspace_id=ws.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(project)
    return _serialize_project(project, user.id, db)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    return _serialize_project(project, user.id, db)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    if payload.title is not None:
        project.title = payload.title.strip()
    if payload.description is not None:
        project.description = payload.description.strip()
    if payload.status is not None:
        project.status = payload.status
    if payload.default_language is not None:
        project.default_language = payload.default_language
    if payload.target_platforms is not None:
        project.target_platforms = payload.target_platforms
    if payload.brand_kit_id is not None:
        kit = db.query(BrandKit).filter(
            BrandKit.id == payload.brand_kit_id,
            BrandKit.workspace_id == project.workspace_id,
        ).first()
        if not kit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Brand kit not found")
        project.brand_kit_id = kit.id

    db.commit()
    db.refresh(project)
    return _serialize_project(project, user.id, db)


@router.delete("/{project_id}")
def delete_project(
    project_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    storage = get_storage_service()
    assets = db.query(MediaAsset).filter(MediaAsset.project_id == project.id).all()
    for a in assets:
        storage.delete(a.storage_key)
        if a.proxy_storage_key:
            storage.delete(a.proxy_storage_key)
        if a.thumbnail_storage_key:
            storage.delete(a.thumbnail_storage_key)
    renders = db.query(RenderAsset).filter(RenderAsset.project_id == project.id).all()
    for r in renders:
        storage.delete(r.storage_key)
        if r.thumbnail_storage_key:
            storage.delete(r.thumbnail_storage_key)

    record_audit_event(
        db,
        action="project.deleted",
        resource_type="project",
        resource_id=project.id,
        user_id=user.id,
        workspace_id=project.workspace_id,
        ip_address=get_client_ip(request),
    )
    db.delete(project)
    db.commit()
    return {"status": "deleted", "project_id": project_id}

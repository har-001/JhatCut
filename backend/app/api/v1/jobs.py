"""Background job tracking and cancellation routes."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_authorized_project, get_current_user, verify_workspace_access
from app.core.database import get_db
from app.models.entities import Job, MediaAsset, User
from app.schemas.studio import JobOut

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobOut)
def get_job_status(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    verify_workspace_access(job.workspace_id, user, db)
    return JobOut.model_validate(job)


@router.get("/project/{project_id}", response_model=List[JobOut])
def list_project_jobs(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = get_authorized_project(project_id, user, db)
    media_ids = [m.id for m in db.query(MediaAsset.id).filter(MediaAsset.project_id == project.id).all()]
    rows = (
        db.query(Job)
        .filter(
            Job.workspace_id == project.workspace_id,
            Job.resource_id.in_(media_ids + [project.id]),
        )
        .order_by(Job.created_at.desc())
        .limit(30)
        .all()
    )
    return [JobOut.model_validate(j) for j in rows]


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    verify_workspace_access(job.workspace_id, user, db)
    if job.status in ("succeeded", "failed", "cancelled"):
        return JobOut.model_validate(job)
    job.cancel_requested = True
    if job.status in ("created", "queued"):
        job.status = "cancelled"
        job.stage = "cancelled"
    db.commit()
    db.refresh(job)
    return JobOut.model_validate(job)

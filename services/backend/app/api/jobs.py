import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.jobs.queue import request_cancel
from app.models import ImportRun, Job, Visitor
from app.security import current_visitor

router = APIRouter(prefix="/v1/jobs", tags=["jobs"])


class JobOut(BaseModel):
    id: int
    kind: str
    status: str
    attempts: int
    progress: dict[str, Any]
    error_code: str | None
    run_after: datetime
    updated_at: datetime


def _owned_job(db: Session, job_id: int, visitor: Visitor) -> Job:
    job = db.get(Job, job_id)
    if job is None or job.owner_id != visitor.id:
        raise ApiError(404, "JOB_NOT_FOUND", "Job not found.")
    return job


@router.get("/{job_id}", response_model=JobOut)
def read_job(job_id: int, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> JobOut:
    job = _owned_job(db, job_id, visitor)
    # error_detail may contain internals; only the stable code goes to the browser.
    return JobOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        attempts=job.attempts,
        progress=job.progress or {},
        error_code=job.error_code,
        run_after=job.run_after,
        updated_at=job.updated_at,
    )


@router.post("/{job_id}/cancel")
def cancel_job(job_id: int, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> dict:
    job = _owned_job(db, job_id, visitor)
    status = request_cancel(db, job_id)
    import_id = (job.payload or {}).get("import_id")
    if status == "cancelled" and import_id:
        # A queued or retry_wait job is cancelled at once and no worker will ever touch it again, so the
        # user-facing import must be closed here; otherwise it stays "queued" and blocks every new import (429).
        db.execute(
            update(ImportRun)
            .where(ImportRun.id == uuid.UUID(import_id), ImportRun.state.in_(("queued", "running")))
            .values(state="cancelled")
        )
        db.commit()
    return {"status": status}

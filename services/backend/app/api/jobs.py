from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.jobs.queue import request_cancel
from app.models import Job, Visitor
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
    _owned_job(db, job_id, visitor)
    return {"status": request_cancel(db, job_id)}

"""A durable job queue stored in a Postgres table.

Lifecycle: queued -> running -> succeeded
                    running -> retry_wait -> running ... -> failed (after max_attempts)
                    running -> cancelled (cooperative, at safe checkpoints)

Key ideas:
* claim() uses FOR UPDATE SKIP LOCKED so many workers can pull jobs without taking the same row.
* A claimed job has a LEASE. If the worker dies, the lease expires and another worker reclaims it.
* `attempts` doubles as a fencing token: a stale worker's late update matches 0 rows and is ignored.
* Handlers must be idempotent, because a crash after doing work but before saving "succeeded"
  means the work will run again.
"""

import json
import random
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal
from app.models import Job

TERMINAL = ("succeeded", "failed", "cancelled")


class Cancelled(Exception):
    """Raised inside a handler when the user asked to cancel."""


class PermanentError(Exception):
    """Raise for failures that will never succeed on retry (bad input, user not found)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


class RetryableError(Exception):
    """Raise for temporary failures (timeouts, provider 429/5xx)."""

    def __init__(self, code: str, detail: str = "", retry_after_s: int | None = None):
        super().__init__(detail or code)
        self.code = code
        self.retry_after_s = retry_after_s


def enqueue(
    db: Session,
    *,
    kind: str,
    payload: dict[str, Any],
    owner_id: uuid.UUID | None = None,
    priority: int = 0,
    dedupe_key: str | None = None,
    max_attempts: int = 5,
) -> int:
    """Insert a job in the CALLER's transaction (commit together with the data it refers to).
    With a dedupe_key, enqueuing the same work twice returns the existing job id."""
    stmt = (
        pg_insert(Job)
        .values(
            kind=kind,
            payload=payload,
            owner_id=owner_id,
            priority=priority,
            dedupe_key=dedupe_key,
            max_attempts=max_attempts,
            progress={},
        )
        .on_conflict_do_nothing(index_elements=["dedupe_key"])
        .returning(Job.id)
    )
    job_id = db.scalar(stmt)
    if job_id is None:
        job_id = db.scalar(select(Job.id).where(Job.dedupe_key == dedupe_key))
    return job_id


CLAIM_SQL = text(
    """
    UPDATE jobs
       SET status = 'running',
           attempts = attempts + 1,
           lease_expires_at = now() + make_interval(secs => :lease),
           heartbeat_at = now(),
           updated_at = now()
     WHERE id = (
           SELECT id FROM jobs
            WHERE (status IN ('queued', 'retry_wait') AND run_after <= now())
               OR (status = 'running' AND lease_expires_at < now())
            ORDER BY priority + LEAST(EXTRACT(EPOCH FROM now() - created_at) / 600.0, 20) DESC, id
            FOR UPDATE SKIP LOCKED
            LIMIT 1)
    RETURNING id, kind, payload, attempts, max_attempts, owner_id, cancel_requested
    """
)


@dataclass
class ClaimedJob:
    id: int
    kind: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    owner_id: uuid.UUID | None
    cancel_requested: bool = False
    progress: dict[str, Any] = field(default_factory=dict)


def claim() -> ClaimedJob | None:
    """Short transaction: pick one job, set its lease, COMMIT. Heavy work happens after this returns."""
    with SessionLocal() as db:
        row = db.execute(CLAIM_SQL, {"lease": get_settings().job_lease_seconds}).mappings().first()
        db.commit()
    return ClaimedJob(**row) if row else None


def _guarded_update(job: ClaimedJob, sql: str, **params: Any) -> bool:
    """Only the worker holding the current attempt may change the row."""
    with SessionLocal() as db:
        result = db.execute(
            text(sql + " WHERE id = :id AND attempts = :attempts AND status = 'running'"),
            {"id": job.id, "attempts": job.attempts, **params},
        )
        db.commit()
        return result.rowcount == 1


def heartbeat(job: ClaimedJob, progress: dict[str, Any] | None = None) -> bool:
    """Extend the lease and save progress. Returns True if the user requested cancellation."""
    with SessionLocal() as db:
        row = db.execute(
            text("""UPDATE jobs SET heartbeat_at = now(), updated_at = now(),
                        lease_expires_at = now() + make_interval(secs => :lease),
                        progress = COALESCE(CAST(:progress AS jsonb), progress)
                    WHERE id = :id AND attempts = :attempts AND status = 'running'
                    RETURNING cancel_requested"""),
            {
                "id": job.id,
                "attempts": job.attempts,
                "lease": get_settings().job_lease_seconds,
                "progress": None if progress is None else json.dumps(progress),
            },
        ).first()
        db.commit()
    if row is None:
        raise Cancelled("lease lost or job removed")  # someone else owns it now; stop quietly
    return bool(row[0])


def complete(job: ClaimedJob, result: dict[str, Any]) -> bool:
    return _guarded_update(
        job,
        "UPDATE jobs SET status = 'succeeded', result = CAST(:result AS jsonb), lease_expires_at = NULL, updated_at = now()",
        result=json.dumps(result),
    )


def mark_cancelled(job: ClaimedJob) -> bool:
    return _guarded_update(job, "UPDATE jobs SET status = 'cancelled', lease_expires_at = NULL, updated_at = now()")


def fail(job: ClaimedJob, code: str, detail: str, retryable: bool, retry_after_s: int | None = None) -> str:
    """Retryable failures back off exponentially with jitter; others (or exhausted ones) fail for good."""
    if retryable and job.attempts < job.max_attempts:
        delay = retry_after_s or min(600, 5 * 2**job.attempts) + random.uniform(0, 3)
        _guarded_update(
            job,
            "UPDATE jobs SET status = 'retry_wait', error_code = :code, error_detail = :detail, "
            "run_after = now() + make_interval(secs => :delay), lease_expires_at = NULL, "
            "updated_at = now()",
            code=code,
            detail=detail[:2000],
            delay=delay,
        )
        return "retry_wait"
    _guarded_update(
        job,
        "UPDATE jobs SET status = 'failed', error_code = :code, error_detail = :detail, "
        "lease_expires_at = NULL, updated_at = now()",
        code=code,
        detail=detail[:2000],
    )
    return "failed"


def fail_exhausted_leases() -> int:
    """Jobs whose lease expired on their LAST attempt would otherwise be reclaimed forever."""
    with SessionLocal() as db:
        result = db.execute(
            text("""UPDATE jobs SET status = 'failed', error_code = 'LEASE_EXPIRED',
                                        lease_expires_at = NULL, updated_at = now()
                                    WHERE status = 'running' AND lease_expires_at < now()
                                      AND attempts >= max_attempts""")
        )
        db.commit()
        return result.rowcount


def request_cancel(db: Session, job_id: int) -> str:
    """Queued jobs are cancelled immediately; running jobs stop at their next heartbeat."""
    row = db.execute(
        text("""UPDATE jobs SET cancel_requested = true,
                    status = CASE WHEN status IN ('queued', 'retry_wait') THEN 'cancelled' ELSE status END,
                    updated_at = now()
                WHERE id = :id AND status NOT IN ('succeeded', 'failed', 'cancelled')
                RETURNING status"""),
        {"id": job_id},
    ).first()
    db.commit()
    return row[0] if row else "already_finished"

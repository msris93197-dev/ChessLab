"""Worker entry point:  python -m app.worker

A loop that claims one job at a time, runs its handler, and records the outcome.
On SIGTERM (Render sends it on deploys) it finishes the current job and exits;
if it is killed mid-job, the lease expires and another worker picks the job up again.
On Render's free plan there is no separate worker service: app/inprocess_worker.py runs this loop inside the API.
"""

import logging
import signal
import time

from app import cleanup
from app.config import get_settings
from app.jobs import queue
from app.jobs.handlers import HANDLERS, evaluator, set_import_state

log = logging.getLogger("chesslab.worker")
_stopping = False


def _request_stop(signum, frame) -> None:
    global _stopping
    _stopping = True
    log.info("stop requested (signal %s); finishing current job", signum)


def run_one(job: queue.ClaimedJob) -> None:
    started = time.monotonic()
    handler = HANDLERS.get(job.kind)
    try:
        if job.cancel_requested:
            raise queue.Cancelled()
        if handler is None:
            raise queue.PermanentError("UNKNOWN_JOB_KIND", job.kind)
        result = handler(job)
        queue.complete(job, result)
        outcome = "succeeded"
    except queue.Cancelled:
        queue.mark_cancelled(job)
        set_import_state(job, "cancelled")
        outcome = "cancelled"
    except queue.PermanentError as exc:
        outcome = queue.fail(job, exc.code, str(exc), retryable=False)
        set_import_state(job, "failed", exc.code)
    except queue.RetryableError as exc:
        outcome = queue.fail(job, exc.code, str(exc), retryable=True, retry_after_s=exc.retry_after_s)
        if outcome == "failed":
            set_import_state(job, "failed", exc.code)
    except Exception as exc:  # unknown bug: retry a few times, then fail visibly
        log.exception("job %s crashed", job.id)
        outcome = queue.fail(job, "INTERNAL", repr(exc), retryable=True)
    log.info(
        "job=%s kind=%s attempt=%s outcome=%s duration_ms=%d",
        job.id,
        job.kind,
        job.attempts,
        outcome,
        (time.monotonic() - started) * 1000,
    )


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    log.info("worker started")
    last_sweep = last_cleanup = 0.0
    while not _stopping:
        if time.monotonic() - last_sweep > 60:
            queue.fail_exhausted_leases()
            last_sweep = time.monotonic()
        if time.monotonic() - last_cleanup > 3600:
            cleanup.run()  # retention policy: expired guests, abandoned exercises
            last_cleanup = time.monotonic()
        job = queue.claim()
        if job is None:
            time.sleep(settings.worker_poll_seconds)
            continue
        run_one(job)
    evaluator().close()
    log.info("worker stopped")


if __name__ == "__main__":
    main()

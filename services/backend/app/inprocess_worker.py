"""Runs the job worker INSIDE the API process, for free hosting.

Render has no free background workers, so on the free plan the API service also works the queue:
set RUN_WORKER_IN_API=true there. Locally and in Compose it stays false and the separate
'worker' container (python -m app.worker) does the work, exactly as before.

It is the same loop as app/worker.py (claim -> run -> record), on a background thread:
- the free API sleeps after ~15 minutes without visitors; queued jobs then wait until the next
  visit wakes it, and the 60 s lease lets an interrupted job be picked up again (attempt 2);
- on shutdown (Render sends SIGTERM on deploys) the loop stops after the current job.
"""

import logging
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import cleanup
from app.config import get_settings
from app.jobs import handlers, queue
from app.worker import run_one

log = logging.getLogger("chesslab.worker")


def _loop(stop: threading.Event) -> None:
    settings = get_settings()
    log.info("in-process worker started")
    last_sweep = last_cleanup = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() - last_sweep > 60:
                queue.fail_exhausted_leases()
                last_sweep = time.monotonic()
            if time.monotonic() - last_cleanup > 3600:
                cleanup.run()  # retention policy: expired guests, abandoned exercises
                last_cleanup = time.monotonic()
            job = queue.claim()
        except Exception:  # e.g. the database is waking up: wait and try again, never kill the API
            log.exception("in-process worker: queue unavailable, retrying in 5 s")
            stop.wait(5)
            continue
        if job is None:
            stop.wait(settings.worker_poll_seconds)
            continue
        run_one(job)  # records success/failure itself; never raises
    if handlers._evaluator is not None:
        handlers._evaluator.close()
    log.info("in-process worker stopped")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """FastAPI lifespan: start the worker thread at startup (if enabled), stop it at shutdown."""
    stop = threading.Event()
    thread = None
    if get_settings().run_worker_in_api:
        thread = threading.Thread(target=_loop, args=(stop,), name="job-worker", daemon=True)
        thread.start()
    yield
    stop.set()
    if thread is not None:
        thread.join(timeout=30)

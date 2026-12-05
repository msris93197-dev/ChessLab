# ADR 0002: A Postgres job queue with leases

Date: 2026-12-05 (records the decision taken in P6) · Status: accepted

## Context
Analysing a game with Stockfish takes seconds, and a Lichess import can bring in 200 games. That work cannot run inside an HTTP request. It must survive restarts (Render restarts the free API, and a worker can be killed mid-job), must not be done twice by two workers, and must let a game the visitor just finished overtake a large background import. The free plan gives one web service and one Postgres database, and nothing else.

## Decision
Jobs live in a `jobs` table in the same Postgres database (`app/jobs/queue.py`):
- `claim()` picks one job in a short transaction with `FOR UPDATE SKIP LOCKED`, so workers never take the same row.
- A claimed job holds a 60 s lease that the worker extends with heartbeats. If the worker dies, the lease expires and another worker reclaims the job.
- `attempts` is a fencing token: every update by a worker matches on it, so a stale worker's late write changes 0 rows.
- Retryable failures back off exponentially with jitter (`retry_wait`), and permanent ones fail immediately.
- Priority with ageing: interactive saves use priority 10, and waiting jobs gain priority over time, so imports are never starved.
- Handlers are idempotent; analysis replaces its evidence rather than appending to it.

## Alternatives considered
- Redis plus Celery or RQ: a second service to host, pay for and keep consistent with Postgres; Render has no free background workers anyway.
- A managed queue (SQS, Cloud Tasks): another account and network hop, and the game row and its job could no longer be committed in one transaction.
- `asyncio` tasks inside the API: lost on every restart, with no retries or visibility.

## Consequences
- A game row and its analysis job are committed together, or not at all.
- Verified by tests (4 threads × 30 jobs claim no duplicates; a stale worker cannot overwrite) and by the P13.07 drills (SIGKILL mid-import resumed after the lease expired, with 0 duplicates).
- On the free plan the worker is a thread inside the API, so work only happens while the API is awake.
- Throughput is bounded by one database; the measured live rate was about 2,000 analysed games per hour (P13.06), far above our needs. Moving to a dedicated worker service later needs no schema change.

# Case study: a race condition that only showed up when React ran twice

**One line:** starting a practice exercise sometimes failed with HTTP 500. The cause was a check-then-act race in "get or create the player's rating". We fixed it with a database constraint instead of Python logic, and proved the fix with a test that fires the request concurrently.

## Symptom

During end-to-end verification of the practice flow, the Practice page occasionally showed "Could not load an exercise." The API log had an HTTP 500 with:

```
psycopg.errors.UniqueViolation: duplicate key value violates unique constraint "concept_ratings_pkey"
```

It happened only for brand-new guests, only on their first exercise, and never in the single-request unit tests.

## Investigation

1. **Only first exercises fail.** The first exercise is when the player's `concept_ratings` row (their Elo rating for "knight fork") is created, so the bug was in creating that row.
2. **Two requests, not one.** The browser's network tab showed two `POST /v1/practice/sessions` calls a few milliseconds apart. In development, React StrictMode runs effects twice to expose unsafe side effects, and the Practice page starts a session in an effect.
3. **The get-or-create was a check followed by an insert** (simplified):

   ```python
   rating = db.get(ConceptRating, (owner_id, concept))
   if rating is None:
       rating = ConceptRating(owner_id=owner_id, concept=concept, rating=1500.0, attempts=0)
       db.add(rating)
   ```

   With two concurrent requests, both run `db.get()` before either commits, both see `None`, and both insert. The second insert violates the primary key and the request fails with 500.

## Root cause

A classic **check-then-act race**. The "check" (`get`) and the "act" (`insert`) are two separate steps, and the database cannot keep them together. Turning StrictMode off would only hide the bug: a double click, a browser retry or two open tabs produce the same two requests in production.

## Fix

Let the database decide, in one atomic statement (`services/backend/app/learning/selector.py`, `concept_rating()`):

```python
db.execute(
    pg_insert(ConceptRating)
    .values(owner_id=owner_id, concept=concept, rating=DEFAULT_RATING, attempts=0, model_version=MODEL_VERSION)
    .on_conflict_do_nothing(index_elements=["owner_id", "concept"])
)
return db.get(ConceptRating, (owner_id, concept), with_for_update=lock, populate_existing=True)
```

`INSERT ... ON CONFLICT DO NOTHING` is safe under any timing: exactly one row exists afterwards, and nobody crashes. The same review found two related problems in the rating update, fixed in the same spirit:

- **Lost updates.** Two exercises finishing at once could both read rating 1500 and each write its own result. The row is now locked (`SELECT ... FOR UPDATE`) while the rating is updated.
- **Exactly once.** A retried "solved" request must not move the rating twice. A guarded update (`UPDATE practice_sessions SET rating_applied = true WHERE id = :id AND rating_applied = false`) succeeds for only the first caller; everyone else skips the rating update (`app/api/practice.py`, `_finish()`).

## The test that prevents a regression

`services/backend/tests/test_api.py::test_simultaneous_practice_starts_do_not_crash` starts four practice sessions for the same new guest at the same moment, from a thread pool, against a real PostgreSQL database:

```python
with ThreadPoolExecutor(max_workers=4) as pool:
    codes = list(pool.map(lambda _: client.post("/v1/practice/sessions", json={}, headers=headers).status_code, range(4)))
assert 500 not in codes
```

It reproduces the double request from StrictMode (and from double clicks or retries) on purpose. It passes with the fix and runs in CI on every push, so a return to a Python check-then-insert would show up as a 500. A second test, `test_practice_flow_updates_rating_once`, checks that the rating moves exactly once per finished exercise and that a resubmitted move gets 409.

## What it taught us

- **Single-user tests cannot find concurrency bugs.** If an operation can be triggered twice, test it twice at the same time.
- **Constraints beat Python checks.** Uniqueness, "exactly once" and "only one writer" belong in the database (unique keys, `ON CONFLICT`, row locks, conditional updates), where they hold however requests interleave.
- **StrictMode is a free race detector.** It helped us here; turning it off would have shipped the bug.
- The same idea runs through the rest of ChessLab: the job queue claims work with `FOR UPDATE SKIP LOCKED` and fences stale workers by attempt number, and saved games are de-duplicated by a unique key rather than by a lookup ([ADR 0002](decisions/0002-postgres-job-queue-with-leases.md)).

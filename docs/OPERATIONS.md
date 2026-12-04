# Operations runbook

Real values for the live deployment. Never write secret values here (passwords, connection strings, tokens).

## Services (free plans)
| Service | Platform | Name | URL / region | Plan |
|---|---|---|---|---|
| Frontend | Vercel | chess-lab | https://chess-lab-lilac.vercel.app (global CDN) | Hobby (free) |
| API (+ worker thread from P6.10) | Render web service (Docker) | chesslab-api | https://chesslab-6kf0.onrender.com (Singapore) | Free |
| Database | Neon | chesslab, branch `production` | ap-southeast-1 (Singapore), direct (non-pooled) connection | Free, Postgres 18 |

Settings that are not in code:
- Render: Root Directory `services/backend`, Dockerfile Path `./Dockerfile`, Docker Command `sh start.sh`, Health Check Path `/health/ready`. `render.yaml` records the same settings.
- Vercel: Root Directory `apps/web`, framework Vite. Headers and SPA rewrite are in `apps/web/vercel.json`.
- Deploy branch: `main` on both Render and Vercel. (During P5 both temporarily deployed `srikanth_dev`.)

Free-plan behaviour:
- The API sleeps after ~15 minutes without requests; the next request waits up to ~1 minute.
- Neon suspends after 5 idle minutes; the first query afterwards takes a moment.
- No uptime pinger: it would keep Neon awake and use up its 100 compute-hours per month.

## Environment variables (names only)
API (Render):
- Set now: DATABASE_URL (Neon direct string), ALLOWED_ORIGINS (Vercel URL + http://localhost:5180), ENVIRONMENT=production, RUN_WORKER_IN_API=true (takes effect from P6.10), ENGINE_HASH_MB, WORKER_POLL_SECONDS.
- Defaults used for now (set when needed): ENGINE_THREADS, ANALYSIS_DEPTH, ANALYSIS_TIME_S, PROVIDER_USER_AGENT, LOG_LEVEL.

Frontend (Vercel): VITE_API_BASE_URL (the Render API URL). It is read at build time, so redeploy after changing it.

When the Vercel or Render URL changes, update ALLOWED_ORIGINS on Render and `connect-src` in `apps/web/vercel.json`.

## Routine commands
- Migrate: automatic, in the API's start command (`sh start.sh`: `alembic upgrade head`, then uvicorn). From a laptop: `DATABASE_URL="$NEON_URL" uv run alembic upgrade head`.
- Seed puzzles (from a laptop; Render free has no Shell): `DATABASE_URL="$NEON_URL" uv run python -m app.seed puzzles ../../data/puzzles_subset.csv` (idempotent).
- Cleanup: automatic hourly in the API's worker thread while it is awake (from P6). Manual: `DATABASE_URL="$NEON_URL" uv run python -m app.cleanup`.
- Queue health: paste `ops/queue_stats.sql` into Neon's SQL Editor (from P13).
- Set NEON_URL without leaving it in shell history: `read -rsp 'Neon connection string: ' NEON_URL; echo`.
- Restart the API: Render, chesslab-api, Manual Deploy, Restart service.

## Logs and queue monitoring (checked on 2026-12-04)
**No secrets in logs.** Searched the Render logs (chesslab-api > Logs) for `Bearer`, `postgresql://`, `npg_` and `password`: no matches. The local Compose logs (`docker compose logs api worker`, 612 lines) have no matches either; there `postgres` appears only in Alembic's harmless `Context impl PostgresqlImpl` line. Tokens travel only in the Authorization header, which is never logged; the database URL is never printed.
Repeat this check after any change to logging or error handling.

**Queue stats** (`ops/queue_stats.sql`): run after every big import.
- Local: `docker compose exec -T db psql -U chesslab -d chesslab < ops/queue_stats.sql`
- Production: paste the file into Neon's SQL Editor (Render's free plan has no Shell). Neon shows each query's result in its own tab (`1: SELECT 2` = 2 rows; a tab with no number returned no rows).

| | Local (2026-12-04) | Production (2026-12-04) |
| --- | --- | --- |
| Jobs by state | analyze_game succeeded 957; import_lichess succeeded 7, cancelled 4 | analyze_game succeeded 100; import_lichess succeeded 5 |
| Waiting jobs | none | none |
| analyze_game p50 / p95, last 24 h | 0.85 s / 1.7 s (n = 8) | no analyses in the last 24 h |
| Failures | none | none |
| Expired leases | none | none |

What to do: queued jobs waiting more than a few minutes, or rows in query 5, mean the worker is not running (see Incidents, "Jobs stuck"); failures in query 4 show which error code to fix first.

## Checks
- `https://chesslab-6kf0.onrender.com/health/live`: the process is up.
- `https://chesslab-6kf0.onrender.com/health/ready`: the process can reach the database.
- The site at https://chess-lab-lilac.vercel.app loads, Play works against Stockfish, and a deep link such as `/methodology` loads (not a 404).

## Incidents
- API down: check Render events and logs; compare /health/live with /health/ready; if a deploy just happened, roll back to the previous deploy. A first response of up to ~1 minute after idle is normal.
- Jobs stuck (from P6): check the Render log for 'in-process worker started' and that RUN_WORKER_IN_API=true; run query 5 in queue_stats.sql. Restarting the API restarts the worker; leases recover within 60 s.
- Neon compute quota used up: something kept the API awake (a pinger, a browser tab left polling). Remove it; the quota resets monthly.
- Browser shows a CORS error: the page's origin is missing from ALLOWED_ORIGINS on Render.
- Browser shows a CSP error: the API URL is missing from `connect-src` in `apps/web/vercel.json`.
- Provider outage (from P7): imports retry with backoff; PGN upload and the demo keep working.
- A secret leaked: reset it at the provider (Neon: Roles, reset password), update the Render variable, restart the API.

## Backups and restore (tested on: 2026-12-04)
Neon free can restore only the last 6 hours, so we also keep our own `pg_dump` backups.
Neon runs Postgres 18 (`SHOW server_version;` → 18.7), so use the `postgres:18` image: pg_dump refuses a newer server.

**Our backup** (from a laptop, Git Bash, run the lines one at a time):
1. `mkdir -p /D/chesslab-backups && cd /D/chesslab-backups` (outside the repo).
2. `read -rsp 'Neon connection string: ' NEON_URL; echo` (direct, non-pooled string; nothing is shown).
3. `MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/backup" postgres:18 pg_dump "$NEON_URL" -Fc --no-owner --no-acl -f /backup/chesslab.dump`

**Restore drill:**
1. `docker run --rm -d --name restore-test -e POSTGRES_PASSWORD=x -p 5439:5432 postgres:18`
2. `MSYS_NO_PATHCONV=1 docker run --rm -e PGPASSWORD=x -v "$(pwd -W):/backup" postgres:18 pg_restore -h host.docker.internal -p 5439 -U postgres -d postgres --no-owner --no-acl /backup/chesslab.dump`
3. Count rows in the scratch database (`docker exec restore-test psql -U postgres -c "..."`) and run the same query in Neon's SQL Editor:
   `SELECT (SELECT count(*) FROM visitors) v, (SELECT count(*) FROM games) g, (SELECT count(*) FROM jobs) j, (SELECT count(*) FROM puzzles) p, (SELECT count(*) FROM tactical_evidence) e, (SELECT version_num FROM alembic_version) rev;`
4. Clean up: `docker stop restore-test`, `rm chesslab.dump`, `unset NEON_URL`.

The dump contains user data: never commit it (`*.dump` is in .gitignore) and never keep it in the repo folder.

| Table | Neon | Restored | Neon branch |
| --- | ---: | ---: | ---: |
| visitors | [n] | [n] | [n] |
| games | [n] | [n] | [n] |
| jobs | [n] | [n] | [n] |
| puzzles | [n] | [n] | [n] |
| tactical_evidence | [n] | [n] | [n] |
| alembic_version | [rev] | [rev] | [rev] |

**Neon restore:** Console > Branches > New branch, include data up to a specific time (within 6 hours), run the count query on that branch in the SQL Editor, then delete the branch. Never use Restore on the main branch for a drill: it replaces the live data. Tried on 2026-12-04: [worked / notes].image (it must not be older than the server), restore into a scratch container, compare row counts.
Write the exact commands used and the counts compared here.

## Measured capacity (not yet measured, see P13)
Engine reply p95 (browser), analysis per game p50/p95 on Render Free, API memory during a 100-game import (512 MB limit), games per hour.

## Release record
| Date | Git revision | Pipeline | Engine | Dataset | Notes |
|---|---|---|---|---|---|
| 2026-11-30 | tag `checkpoint-a` | none yet (P6) | browser: Stockfish 19 lite single-thread; API image: Stockfish 15.1 | none yet | Checkpoint A: first public deployment; Play works against the browser engine; Review not live until P6. |

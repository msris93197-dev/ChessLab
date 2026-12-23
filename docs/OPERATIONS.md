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
- No uptime pinger: it would keep Neon awake and use up its 100 compute-hours per month (ADR 0006).
- Instead, every page load pings `/health/live` and the header shows "Server waking up" / "Server ready" (P15.14), so the API wakes while the visitor reads or plays.

## Environment variables (names only)
API (Render):
- Set now: DATABASE_URL (Neon direct string), ALLOWED_ORIGINS (Vercel URL + http://localhost:5180), ENVIRONMENT=production, RUN_WORKER_IN_API=true (takes effect from P6.10), ENGINE_HASH_MB, WORKER_POLL_SECONDS.
- Defaults used for now (set when needed): ENGINE_THREADS, ANALYSIS_DEPTH, ANALYSIS_TIME_S, PROVIDER_USER_AGENT, LOG_LEVEL.
- Optional GitHub sign-in (P15.13): GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET (secret), AUTH_REDIRECT_URL (`https://chess-lab-lilac.vercel.app/auth/callback`). Leave the first two unset and sign-in stays hidden. Never put any of them in a VITE_ variable.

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

**Neon restore:** Console > Branches > New branch, include data up to a specific time (within 6 hours), run the count query on that branch in the SQL Editor, then delete the branch. Never use Restore on the main branch for a drill: it replaces the live data. Tried on 2026-12-04: [worked / notes].

## Failure drills (2026-12-05, local Compose stack)
1. **Stockfish missing.** Stopped the worker and started one with `docker compose run -d --name drill-worker -e STOCKFISH_PATH=/nope worker`, then saved a game with a knight-fork candidate (34 positions). The job went to `retry_wait` with `ENGINE_UNAVAILABLE` (attempt 1, 54 ms). After `docker rm -f drill-worker` and `docker compose start worker`, it succeeded on attempt 2 about 11 s later (5 s backoff + jitter). Note: a game with no fork candidate never starts the engine, so it succeeds even without Stockfish; use a real game for this drill.
2. **Lichess unreachable.** Started a worker with `-e HTTPS_PROXY=http://127.0.0.1:9` (all outbound HTTPS fails, the database still works) and imported 3 games. The import job went to `retry_wait` with `PROVIDER_NETWORK`; `/v1/demo/review` still returned 200. With the normal worker back, the import succeeded on attempt 2 about 8 s later.
3. **Worker killed mid-import.** Imported 40 games; when 10 were fetched, `docker compose kill worker` (SIGKILL, no clean shutdown), then `docker compose start worker`. The job stayed `running` until its 60 s lease expired, was reclaimed, and finished on attempt 2 (64 s after the kill). Result: 40 games, 40 distinct Lichess ids, 40 analysis jobs, 40 analysis runs, 0 duplicate findings.

All three behave as designed. Small cosmetic issues seen: after a successful retry, `GET /v1/jobs/{id}` still shows the previous attempt's `error_code`, and `progress` can show the last throttled heartbeat (e.g. `positions_analyzed: 0`) rather than the final count.

## Measured capacity (2026-12-04, 20:00–20:06 UTC; Render Free web service, Neon Free, Vercel Hobby)
**Engine reply in the browser** (live site, headless Chromium on a 12-thread laptop, opening position, 7 replies per strength; the browser engine runs on the visitor's device, so slower devices take longer for the first move):

| Opponent | Reply median (on screen) | Reply max | Engine `go` → `bestmove` median | First move incl. engine start-up |
| --- | ---: | ---: | ---: | ---: |
| Beginner (100 ms) | 151 ms | 183 ms | 105 ms | 0.6 s |
| Casual (200 ms) | 250 ms | 282 ms | 203 ms | 0.9 s |
| Club (400 ms) | 450 ms | 500 ms | 405 ms | 0.7 s |
| Strong (800 ms) | 850 ms | 851 ms | 804 ms | 1.1 s |
| Maximum (1500 ms) | 1566 ms | 1581 ms | 1508 ms | 1.8 s |
| Original minimax engine | 472 ms | 535 ms | – | 1.1 s |

Stockfish replies take its move time plus about 50 ms; the move time is what to tune if a strength feels slow.

**Analysis per game on Render Free** (worker thread inside the API; save via `POST /v1/games` until the job is `succeeded`, so queue wait is included): 10 Lichess games of 40–108 plies, saved one at a time: p50 3.7 s, max 11.6 s (2.3, 2.4, 2.4, 2.4, 2.8, 4.6, 5.1, 6.9, 7.0, 11.6 s). All succeeded on attempt 1.

**100-game imports:**
- maia1, 100 games: fetched in 11 s (1 excluded), 99 analysed in 181 s → about 1.8 s per game, roughly 1,900 games per hour.
- maia5, 100 games: fetched in about 20 s, 100 analysed in 149 s (about 2,400 games per hour).
- During the maia5 import (32 s in, 5 of 100 analysed), a separately saved game was analysed in 6.5 s: interactive saves still jump the queue.

**API memory during the imports** (Render > chesslab-api > Metrics > Memory, 20:00–20:06 UTC): peak [n] MB of 512 MB.

Caveats: the API was already awake; after about 15 idle minutes Render puts it to sleep and the first request then waits about a minute. Render Free's CPU is shared and limited, so these numbers can be slower at busy times. Analysis is fast mainly because only positions with a knight-fork candidate reach the engine (most positions never do); with hanging pieces (P15.03) it is about 3.2× slower, see below. Re-measure after changing engine depth, time limits or the candidate cap.

## Hanging-piece filter cost (P15.02, 2026-12-10)

Counted with `hanging_candidate()` and `knight_fork_candidates()` over the 716 imported Lichess games in the local Compose database (24,531 of the player's moves). No engine calls were made; this counts the moves each filter would send to the engine.

| Filter | Player moves sent to the engine |
|---|---|
| Knight fork (`forks-v1`) | 1,075 (4.4%) |
| Hanging piece | 2,269 (9.2%) |
| Hanging piece only (new work) | 2,072 (8.4%), about 5.8 extra engine calls per game |

Each hanging candidate costs two engine calls (the move played and the best move). When both filters pass, P15.03 reuses the played move's score instead of asking the engine twice.

## Analysis throughput with hanging pieces (P15.03, 2026-12-11)

Same 100 imported Lichess games, same machine (local Compose API container, Stockfish 15.1, depth 14 / 0.5 s, same candidate cap), run once with the hanging check switched off and once with `forks-hanging-v1`:

| Pipeline | 100 games | Per game | Games per hour | Findings |
|---|---:|---:|---:|---|
| Knight forks only (as `forks-v1`) | 31.3 s | 0.31 s | about 11,500 | 0 knight forks |
| `forks-hanging-v1` | 99.7 s | 1.00 s | about 3,600 | 15 hanging pieces |

The hanging check makes analysis about **3.2× slower**. Through the real worker (job queue included) the backfill of all 746 local games ran at about 1.6 s per game (median 1.3 s).

**Render Free estimate, not yet measured:** the P13.06 numbers above (about 1.8–1.5 s per game, 1,900–2,400 games per hour) were measured on Render with `forks-v1`. At 3.2× they become about 5–6 s per game, roughly 600–750 games per hour: a 100-game import takes about 10 minutes instead of 3. That is still within the free tier, because interactive saves jump the queue. The live API runs `main`, so it can only be measured after the P15 merge: repeat the 100-game imports from P13.06 in P15.16 and replace this estimate.

**Backfill:** `python -m app.backfill` queues one low-priority job per stored game for the current pipeline version; the dedupe key includes the version, so running it twice is safe. Run it once against Neon after `forks-hanging-v1` is deployed, or old games show as unanalysed in the review. Check first that the new API is live (`/v1/auth/providers` answers): if an old worker picks up the jobs, it marks them succeeded without running the new pipeline, and the dedupe keys then block a second run. That happened for v1.1.0; the fix was to delete those jobs in the Neon SQL Editor (`delete from jobs where kind = 'analyze_game' and dedupe_key like '%:forks-hanging-v1' and status in ('succeeded', 'failed', 'dead');`) and run the backfill again.

## Release check (P14.09)
`ops/release-check.cjs` runs the "Deployment verification" journeys in a fresh browser profile (like an incognito window) against any deployment:

    cd apps/web && node ../../ops/release-check.cjs https://chess-lab-lilac.vercel.app https://chesslab-6kf0.onrender.com

It covers: API ready, Play as Black with a legal engine reply, resign → review → finished analysis, deep-link reloads (`/review/<id>`, `/practice/<id>`, `/methodology`, `/demo`, `/games`), a practice attempt that persists after refresh, a real Lichess import, a re-import without duplicates, a real Chess.com import (P15.08), a keyboard-only move, an unfinished game resumed after a refresh, a review with a hanging-piece finding (P15.16), cancelling a batch, valid and invalid PGN uploads, the public demo, and a console free of CORS, mixed-content, missing-asset and CSP errors. It creates throwaway guest data (deleted after 30 days) and imports a few games from the public Lichess bot `maia1` and the public Chess.com account `hikaru`.

Results on 2026-12-05: **17/17 on the local Compose stack and 17/17 on the live site** (before the v1.0.0 merge). Run it again after every merge to main.

With the Chess.com import check added in P15.08 there are 18 checks: **18/18 on the local Compose stack on 2026-12-14**.

P15.16 adds three more (21 in total): a move typed into "Type your move" and the engine's reply, the unfinished game coming back after a refresh, and a review that shows a hanging-piece finding (the saved game `1. d4 e5 2. Bg5 Qxg5`, which the `forks-hanging-v1` pipeline must report). **21/21 on the local Compose stack and 21/21 on the live site on 2026-12-14** (v1.1.0).

P16.17 adds five more (26 in total): a finished game's moves all scored in the browser and saved, the blunder `2. Bg5` marked with the best move, the server naming its tactic (Hanging piece), a review with a missed knight fork (`10... Nc2+` in the real Lichess game dTif4lPB, cut after move 11; the manual's queen-fork game was replaced because queen forks are off since P16.08), and a practice attempt on pins. Two older checks changed: the re-import check now counts duplicate games instead of games (maia1 often finishes a new game between the two imports), and the console check ignores the expected 404 of `GET /v1/games/<id>/move-evals` for a game that has no scores yet. **26/26 on the local Compose stack with the P16 code on 2026-12-23**; live: fill in after the deploy.

Not covered by the script, checked by hand: promotion to all four pieces (unit-tested in `chessHelpers.test.ts`; the dialog works with Tab, Enter and Escape), the Lichess-unreachable and restart drills (see "Failure drills"), and another device on another network (open the live link on a phone over mobile data).

The release check found one bug, fixed for v1.0.0: cancelling an import whose job was still waiting (`queued`, or `retry_wait` after a Lichess error) cancelled the job but left the import `queued`, so that guest got 429 on every later import. The cancel endpoint now closes the import too; `test_cancelling_a_queued_import_frees_the_import_slot` covers it.

## GitHub sign-in (P15.13)
Setup, once per environment (GitHub > Settings > Developer settings > OAuth Apps > New OAuth App):
- Production app: Homepage URL `https://chess-lab-lilac.vercel.app`, Authorization callback URL `https://chess-lab-lilac.vercel.app/auth/callback`. Copy the Client ID, generate a client secret, and set GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET and AUTH_REDIRECT_URL on Render. Save; Render redeploys.
- Local app (optional, a separate OAuth App): callback `http://localhost:5180/auth/callback`; put the two values in `services/backend/.env` (never committed) or export them for Compose.
- Check: `GET /v1/auth/providers` returns `{"github": true}` and the header shows "Sign in with GitHub".

How it works: the API stores the hash of a single-use `state` tied to the guest who clicked; GitHub sends the browser to `/auth/callback`; the page posts the code and state back with the same guest token; the API reads the GitHub profile (no scopes; the access token is dropped), moves the guest's games, imports, jobs, practice sessions and ratings into the account in one transaction (where both have a rating for a concept, the one with more attempts wins; a game already in the account is kept once), deletes the guest, and returns a token for this device. Tables: `accounts`, `account_sessions`, `oauth_states` (migration `38e89e162c81`). Cleanup keeps accounts but removes expired device sessions and states.

Incidents: "Sign-in link has expired" means the state was older than 10 minutes, already used, or started in another browser; try again. `GITHUB_ERROR` (502): the code was rejected (wrong secret, or AUTH_REDIRECT_URL differs from the OAuth App's callback) or GitHub was unreachable. To rotate the secret: generate a new one on GitHub, update Render, then delete the old one.

## Cold start (P15.14, 2026-12-14 06:39 UTC)
Measured with `curl` from a laptop after the API had been idle: first `GET /health/live` 32.5 s, the next one 0.13 s, then `GET /health/ready` (database) 0.27 s. With the page-load ping, a visitor who opens Review more than about 30–60 s after arriving finds the server already awake.

## Full game analysis in the browser (P16.02, 2026-12-14)
The review page scores every position with a second Stockfish worker (`stockfish-19-lite-single.js`) at a fixed depth (ADR 0007). Measured in headless Chromium on a 12-thread laptop, on a 67-ply game Stockfish played against itself:

| depth | whole game | slowest position |
|---|---|---|
| 10 | 0.9 s | 0.05 s |
| 12 | 3.2 s | 0.20 s |
| 14 | 7.7 s | 0.36 s |

Depth 14 was chosen: the same depth as the server, and still well under a minute for a 40-move game on a laptop several times slower. The engine is single-threaded, so phones take longer; the page shows progress and a Cancel button.

## Naming the tactic behind each mistake (P16.05)
- Saving move scores queues a `check_mistakes` job (priority 10) when the player made a mistake or blunder. The worker checks at most `MAX_MISTAKES_CHECKED` (default 12) of them per game, blunders first, with the server's Stockfish. Each one costs the same engine calls as one position of the whole-game scan.
- Follow it like any job: `select kind, status, progress from jobs where kind = 'check_mistakes' order by id desc limit 5;` (progress shows `mistakes_checked` of `mistakes_total`).
- Coverage for one game: `select count(*) filter (where checked), count(*) filter (where tactic is not null) from move_evals where game_id = '…' and move_class in ('mistake', 'blunder');` (the player's and the opponent's together).
- A game whose mistakes stay unchecked: the job failed or is still queued behind imports. Saving the scores again (opening the review after "Check every move") queues a new job.

## Forks by any piece (P16.07)
- `PIPELINE_VERSION` is now `forks-any-hanging-v1`: after deploying, run `python -m app.backfill` once on each database (as for v1.1.0, see "Analysis throughput with hanging pieces"), or old games show as unanalysed.
- The migration `d0a20607c84b` renames the concept `knight_fork` to `fork` in findings, puzzles, practice sessions, ratings and mistake labels. Render runs it on deploy. Check on Neon afterwards: `select concept, count(*) from concept_ratings group by concept;` shows no `knight_fork`.
- The candidate cap per position is unchanged (3), but many more positions now have a candidate: on the 840 imported games of the local database the scan took 3.03 s per game (p90 6.30 s) instead of 1.06 s (p90 2.34 s), and found 29 forks instead of 11 (P16.08). See "Performance and free-tier check (P16.16)".

## Pins, skewers, discovered attacks and mates (P16.09 to P16.11)
- These run only in the `check_mistakes` job, never in the whole-game scan, so `PIPELINE_VERSION` does not change and no backfill is needed. They name mistakes in games whose scores are saved after the deploy; to name older mistakes, open the game and choose "Check every move" again.
- Engine cost per checked move: the two shared searches (the move played and the best move, also used by the mate check), plus at most 3 candidate searches for each of fork, pin, skewer and discovered attack (12), plus the hanging-piece check when its cheap filter passes. Each search is limited to depth 14 / 0.5 s. Most positions have few or no candidates. Measured cost: see "Performance and free-tier check (P16.16)".
- Mates: a move where the browser's scores show a missed or allowed mate in 1 or 2 is checked even if it is only an inaccuracy, and before blunders, inside the same `MAX_MISTAKES_CHECKED` budget.
- Switching a detector off (P16.13, when its measured precision misses the ADR 0007 bar): set `DISABLED_DETECTORS` on Render to a comma-separated list of concepts (`pin`, `skewer`, `discovered_attack`, `mate`, `allowed`, …) and redeploy; both directions of that concept stop being reported in new mistake checks. Stored findings stay until the game is checked again. The whole-game scan is not affected: forks there are limited with `FORK_PIECES` (P16.08). Since P16.13 the default is `discovered_attack` (below the bar, `evaluation/RESULTS.md` Part 4): set `DISABLED_DETECTORS=discovered_attack` on Render too.
- The migration `a4658e934177` adds `kind` to the evidence key `uq_evidence_ply`, because one move can both miss a mate and allow one. Render runs it on deploy. Its downgrade deletes the `allowed_tactic` rows that would break the old key.

## Puzzles for every concept (P16.14, 2026-12-22)
- `data/puzzles_subset.csv` is now `lichess-puzzles-2026-12-22-seed42`: 12,952 puzzles (about 2,000 per concept; back-rank mates 1,219), from the 6,217,718-row Lichess dump with the same filters as before. Counts per concept and pool are in `data/manifests/lichess-puzzles-2026-12-22-seed42.json`; the old manifest (`lichess-puzzles-2026-12-03-seed42`, v1.1.0) is kept. Building it reads the whole 300 MB dump and took about 40 minutes on a laptop.
- A puzzle tagged with several themes goes to one concept: a mate in 1 or 2 first (`back_rank_mate` if also tagged `backRankMate`, else `mate`), then fork, pin, skewer, discovered attack, hanging piece.
- Seed from a laptop, as before: `DATABASE_URL="$NEON_URL" uv run python -m app.seed puzzles ../../data/puzzles_subset.csv`. Seeding is idempotent (`ON CONFLICT DO NOTHING`), so puzzles that are already stored keep their concept and pool; the new file only adds puzzles. On the local dev database it added 12,713 puzzles in 15 s.
- Size (local dev database, 2026-12-22): the `puzzles` table grew from 2.7 MB (3,982 puzzles) to 7.3 MB (16,695); the database from 16 to 20 MB. Neon Free allows 0.5 GB. Neon after seeding: fill in (`select pg_size_pretty(pg_total_relation_size('puzzles')), pg_size_pretty(pg_database_size(current_database()));` in the Neon SQL Editor).
- Blind assessment now picks the concept with the fewest finished blind attempts (ties at random), so a player is tested on every idea in turn.
- Discovered attacks are switched off in reviews (P16.13), but their puzzles stay: practising the idea does not depend on the detector.

## Performance and free-tier check (P16.16, 2026-12-23)
Local numbers were measured on a 12-thread laptop (Compose stack, Stockfish 15.1 at depth 14 / 0.5 s, 1 thread). Live numbers are filled in after the P16 deploy; the queries are below.

| What | Where | Measured |
|---|---|---|
| Every-move analysis in the browser, 67 plies, depth 14 | laptop, headless Chromium (P16.02) | 7.7 s (slowest position 0.36 s) |
| Every-move analysis in the browser, 40-move game | mid-range phone, live site | fill in after the deploy |
| Whole-game scan per game (`forks-any-hanging-v1`) | local Compose, 840 games, 3 workers (P16.08) | 3.03 s (p90 6.30 s); was 1.06 s (p90 2.34 s) with knight forks only |
| Mistake check per game (discovered attacks off) | local, 30 games, `evaluation/measure_mistake_check.py` | p50 0.3 s, p90 2.3 s, max 3.7 s; 50 mistakes checked (0.41 s each), 2 named. 13 of the 30 games had no player mistake to check (several are 1–3-ply test games), which pulls the median down |
| Mistake check per game | Render, from `jobs.result` | fill in after the deploy |
| Puzzles table / whole database | local dev database (P16.14) | 7.3 MB / 20 MB |
| Puzzles table / whole database | Neon | fill in after seeding |

Measure the mistake check yourself, after `docker compose up --build -d` so the image has the current code (from the repo root; in Git Bash put `MSYS_NO_PATHCONV=1` in front; nothing is written to the database):

    docker compose run --rm -e PYTHONPATH=/app -v "$(pwd)/evaluation:/ev" api python /ev/measure_mistake_check.py --games 30

It scores each game with the server's Stockfish at depth 14 in place of the browser, then times only `check_mistakes`.

On Render, every finished job records its engine time in `jobs.result` (`seconds`, from P16.16). In the Neon SQL Editor:

    select kind, count(*), percentile_cont(0.5) within group (order by (result->>'seconds')::float) as p50,
           percentile_cont(0.9) within group (order by (result->>'seconds')::float) as p90, max((result->>'seconds')::float)
    from jobs where status = 'succeeded' and result ? 'seconds' group by kind;

Free-plan budget:
- Render Free: 750 instance hours a month per workspace and the API sleeps when idle, so one service cannot run out. Check Render > Workspace > Billing > Free usage once a month.
- Neon Free: 0.5 GB of storage and 100 compute hours a month. Storage after P16.14 is about 20 MB plus games; compute: Neon > Project > Monitoring.
- Vercel Hobby: the site is static files; the browser engine (Stockfish WASM) is downloaded once per visitor and cached.
- If the mistake check is too slow on Render (p90 over about 30 s), lower `MAX_MISTAKES_CHECKED` (default 12) or `MAX_CANDIDATES_PER_POSITION` (default 3) on Render; if the browser analysis is too slow on phones, lower `ANALYSIS_DEPTH` in `apps/web/src/game/analyseGame.ts` (ADR 0007 explains the trade-off).

Decision (2026-12-23): no change. Locally the mistake check takes at most 3.7 s per game (p90 2.3 s), far under the 30 s limit above. Render Free has a fraction of one processor, so expect it to be several times slower there: check the Render rows after the deploy (P16.17) before calling this settled.

## Troubleshooting: Vitest says "no tests" on Windows (P15.15)
Symptom: `npx vitest run` in `apps/web` fails every file with `TypeError: Cannot read properties of undefined (reading 'config')` at the first `describe`, and the summary says `Tests  no tests`. The same command works in another terminal.

Cause: the folder was opened as `d:\my_learning\...` (VS Code and Antigravity terminals use a lower-case drive letter). Vitest normalises its root to `D:`, but npx loads Vitest from the `d:` path, so each worker gets two copies of the test runner. Vitest's file cache (`node_modules/.vitest-cache`) made it look random: whichever spelling ran first decided which one broke.

Fix: run `npm test`. It starts `scripts/run-vitest.mjs`, which switches to the folder's real spelling (`fs.realpathSync.native`) before starting Vitest. CI uses the same command. If you run Vitest directly, `cd /d D:\...` first; if it still fails, delete `node_modules/.vitest-cache`.

## Release record
| Date | Git revision | Pipeline | Engine | Dataset | Notes |
|---|---|---|---|---|---|
| 2026-11-30 | tag `checkpoint-a` | none yet (P6) | browser: Stockfish 19 lite single-thread; API image: Stockfish 15.1 | none yet | Checkpoint A: first public deployment; Play works against the browser engine; Review not live until P6. |
| 2026-12-05 | tag `v1.0.0` (main after the P14 merge) | `forks-v1`, explanations `fork-template-v1`, learner `elo-v1` | API image: Stockfish 15.1 (depth 14 / 0.5 s); browser: stockfish.js 19.0.1 | puzzles `lichess-puzzles-2026-12-03-seed42` (3,982); evaluation sample `real_positions_v1` (200) | Release 1.0: everything live, measured and documented. Release check 17/17 on the live site; evaluation in `evaluation/RESULTS.md`; capacity above. |
| 2026-12-14 | tag `v1.1.0` (main after the P15 merge) | `forks-hanging-v1`, explanations `fork-template-v1`, learner `elo-v1` | API image: Stockfish 15.1 (depth 14 / 0.5 s); browser: stockfish.js 19.0.1 | puzzles `lichess-puzzles-2026-12-03-seed42` (3,982, including 1,991 hanging-piece puzzles); evaluation samples `real_positions_v1` (200) and `hanging_positions_v1` (160) | Release 1.1: hanging pieces, Chess.com import, resume after refresh, typed moves, flip/take back/clock, wake-up pill, optional GitHub sign-in. Release check 21/21 locally and 21/21 live (after the Render redeploy); `forks-hanging-v1` backfill on Neon: 341 analyses succeeded. |

## Analysing imported games in the browser (P16.06)
- Imports still get only the server's cheap scan (forks and hanging pieces). Opening an imported game's review scores it in the browser like any other game.
- The Games page shows "Every move: scored / not yet" and, when some games are not scored, an "Analyse all in this browser" panel. It scores the games one at a time with one Stockfish worker and saves each one with `PUT /v1/games/{id}/move-evals?background=true`, so the mistake check runs at priority 0, behind games people are looking at.
- What is left is kept in the browser's `localStorage` under `chesslab.bulkAnalysis` (game ids only). After a reload the panel offers Continue; "Forget the rest" deletes the key. A game that cannot be loaded or saved is skipped and counted; an engine failure pauses the run.
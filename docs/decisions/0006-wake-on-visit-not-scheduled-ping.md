# ADR 0006: Wake the API when someone visits, not on a schedule

Date: 2026-12-14 (P15.14) · Status: accepted

## Context
The API runs on Render's free plan, which puts it to sleep after about 15 idle minutes. The first request after that waited 32.5 s on 2026-12-14 (06:39 UTC, `GET /health/live` with curl from a laptop; the next request took 0.13 s), and up to about a minute in earlier measurements. A visitor who plays first and opens a review later should not pay that wait at the moment they click.

## Decision
Every page load sends one `GET /health/live` (`wakeServer` in `apps/web/src/api/client.ts`), and the header shows a status pill: "Server waking up", then "Server ready" (or "Server unreachable" after 2 minutes). `/health/live` does not touch the database. There is no scheduled ping.

## Alternatives considered
- A GitHub Actions cron every 10–14 minutes: it keeps the API awake around the clock. 24 h × 31 days = 744 instance-hours, which nearly uses up Render's 750 free hours per workspace on this one service. Worse, an awake API runs the in-process worker, which polls the job queue in Neon every 2 seconds (`WORKER_POLL_SECONDS` on Render), so Neon would never suspend: even at the smallest compute size (0.25 CU) a month awake is about 186 compute-hours, well over the free plan's 100. Scheduled workflows can also be delayed at busy times, and GitHub disables them after 60 days without commits.
- An external uptime pinger (UptimeRobot and similar): same quota problem, plus a third-party account to manage.
- A paid Render instance (always on): removes the problem, but the project is meant to run at no cost.

## Consequences
- The first visitor after a quiet period still triggers a cold start, but it happens while they read or play, not when they ask for a review. Play never needs the server.
- No change to free-plan quotas: the server is awake only while people use it, as before.
- If the site ever has steady traffic, or a paid plan, revisit this ADR.

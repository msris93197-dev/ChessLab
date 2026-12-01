-- Queue health at a glance.
-- Local (Git Bash):  docker compose exec -T db psql -U chesslab -d chesslab < ops/queue_stats.sql
-- Production:  Neon console > SQL Editor, then paste (Render's free plan has no Shell).

-- 1. How many jobs in each state, by kind
SELECT kind, status, count(*) FROM jobs GROUP BY kind, status ORDER BY kind, status;

-- 2. Waiting time of queued jobs (oldest first): is the worker keeping up?
SELECT id, kind, priority, now() - created_at AS waiting FROM jobs
WHERE status IN ('queued', 'retry_wait') ORDER BY created_at LIMIT 20;

-- 3. Total time from enqueue to finish, last 24 hours (p50 / p95 in seconds)
SELECT kind, count(*) AS n,
       percentile_cont(0.5)  WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM updated_at - created_at)) AS p50_s,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM updated_at - created_at)) AS p95_s
FROM jobs WHERE status = 'succeeded' AND updated_at > now() - interval '24 hours' GROUP BY kind;

-- 4. Failures by error code (what should you fix first?)
SELECT kind, error_code, count(*) FROM jobs WHERE status = 'failed'
GROUP BY kind, error_code ORDER BY count(*) DESC;

-- 5. Running jobs whose lease already expired (did a worker die?)
SELECT id, kind, attempts, lease_expires_at FROM jobs
WHERE status = 'running' AND lease_expires_at < now();
# ChessLab

**Turn your chess games into evidence-backed tactical lessons, then practise the idea in new positions.**

[Live app](https://YOUR-APP.vercel.app) · [90-second demo](LINK) · [Methodology](https://YOUR-APP.vercel.app/methodology)

![Review screen](docs/img/review.png)

## What it does
1. Play against Stockfish (in your browser) or against my original minimax engine.
2. Import your Lichess games (or upload PGN). A background worker analyses them.
3. See *verified* missed knight forks: the move, the line, the material it wins, and why.
4. Practise the same idea on new Lichess puzzles chosen for your level; track honest progress.

## What I built vs. what I integrated
| Built by me | Integrated |
|---|---|
| Original minimax + alpha-beta engine (kept as a playable baseline) | Stockfish (GPLv3) for play and analysis |
| Fork detector: candidate generation + engine-verified benefit | python-chess, chess.js, react-chessboard |
| Postgres job queue with leases, heartbeats, retries, fencing | Lichess API and CC0 puzzle database |
| Evidence records + deterministic explanations | FastAPI, SQLAlchemy, React, Vite |
| Elo-based learner model and adaptive selection | Render, Neon, Vercel, GitHub Actions |
| Evaluation pipeline (labelled positions, Wilson intervals) | |

## Architecture
Browser (React + Stockfish WASM) -> FastAPI -> PostgreSQL (data + job queue) <- Worker (python-chess + Stockfish)

Key decisions: see docs/decisions.

## Results (real numbers only)
- Detector precision on [N] independently labelled real-game positions: [P]% (95% CI [a-b]%), recall [R]% (95% CI [c-d]%).
- Theme agreement on [M] held-out Lichess puzzles: [X]% (agreement, not ground truth).
- Analysis time per game on Render's free instance: p50 [x] s, p95 [y] s.
- [K] automated tests (unit, Postgres integration, Playwright e2e) run in CI.

## Run locally
    docker compose up --build              # db (5433), api (8010), worker
    cd apps/web; npm ci; npm run dev       # http://localhost:5180

## Limitations
Hosted on free plans: the API sleeps when idle, so the first visit can take about a minute while it wakes up.
Finite search budgets; detections are not a complete census; practice ratings are a provisional local scale;
practice gains are not proof of tournament improvement.

## Licence and credits
GPLv3. See THIRD_PARTY_NOTICES.md.
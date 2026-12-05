<p align="center"><img src="apps/web/public/favicon.svg" width="72" alt="" /></p>

<h1 align="center">ChessLab</h1>

<p align="center"><strong>Turn your chess games into evidence-backed tactical lessons, then practise the idea in new positions.</strong></p>

<p align="center">
  <a href="https://chess-lab-lilac.vercel.app">Live app</a> ·
  <a href="https://chess-lab-lilac.vercel.app/demo">Sample review</a> ·
  <a href="https://chess-lab-lilac.vercel.app/methodology">Methodology</a> ·
  <a href="docs/decisions">Design decisions</a> ·
  <a href="docs/case-study.md">Case study</a>
</p>

![ChessLab demo: play, review a missed fork, practise it, see progress](docs/img/demo.gif)

> Hosted on free plans: the first visit after a quiet period can take about a minute while the API wakes up. The Play page works immediately, because the engine runs in your browser.

## What it does

1. **Play** Stockfish (WebAssembly, in your browser) at five strengths, or my original minimax engine.
2. **Import** your recent Lichess games or upload a PGN file. A background worker analyses every game.
3. **Review** verified missed knight forks: the move you played, the fork you missed, the engine line that proves it, and the material it wins.
4. **Practise** the same idea on Lichess puzzles chosen for your level, then take a **blind test** (theme hidden, no hints) to see what you spot on your own.
5. **Track** an honest, per-concept practice rating and your missed forks per 10 games.

| Review a finding | Practise the idea |
|---|---|
| ![Review screen](docs/img/review.png) | ![Practice screen](docs/img/practice.png) |

## What we built vs. what we integrated

| Built by us | Integrated |
|---|---|
| Fork detector: rule-based candidates plus engine-verified benefit, with negative tests | Stockfish 15.1 (server) and Stockfish.js 19 (browser), GPLv3 |
| Postgres job queue: `SKIP LOCKED` claims, leases, heartbeats, fencing, retries with back-off, priority ageing | python-chess, chess.js, react-chessboard |
| Evidence records and deterministic, template-based explanations | Lichess API and the CC0 Lichess puzzle database |
| Elo learner model with adaptive puzzle selection and logged predictions | FastAPI, SQLAlchemy, Alembic, React, Vite, Tailwind CSS |
| Evaluation pipeline: frozen spec, stratified labelling sample, Wilson intervals, versioned reports | Vercel, Render, Neon, GitHub Actions |
| Original minimax + alpha-beta engine, kept as a playable baseline | |

## Architecture

```
Browser (React + TypeScript, Stockfish WASM in a Web Worker)
   │  HTTPS + JSON, guest token
   ▼
FastAPI (validation, guest auth, ownership checks, rate limits) ──► PostgreSQL (all data + the job queue)
                                                                        ▲
Worker (python-chess + native Stockfish) ── claims jobs ────────────────┘
```

Locally the worker is its own container; on Render's free plan it runs as a thread inside the API. Key choices are recorded as ADRs:
[browser play with server re-validation](docs/decisions/0001-browser-play-with-server-revalidation.md) ·
[Postgres job queue with leases](docs/decisions/0002-postgres-job-queue-with-leases.md) ·
[evidence before prose](docs/decisions/0003-evidence-before-prose.md) ·
[bounded engine budgets](docs/decisions/0004-bounded-engine-budgets-and-coverage.md) ·
[Elo baseline first](docs/decisions/0005-elo-baseline-before-complex-models.md).

## Results (measured, 2026-12-04)

- **Detector on real games:** 200 labelled positions from 667 Lichess games (9 missed forks). Across 4 evaluation runs, precision was 89–100% and recall 78–100%. With only 9 positives the intervals are wide (7 of 9 has a 95% Wilson interval of 45–94%). The labels were produced with AI and engine assistance and have not yet had a second, human review. Full report: [evaluation/RESULTS.md](evaluation/RESULTS.md).
- **Theme agreement on 377 held-out Lichess puzzles:** 80%. The detector flagged none of the 198 non-fork puzzles (precision 100%, 95% CI 96–100%) and about 58% of the 179 knight-fork puzzles. Puzzle tags are machine-made, so this is agreement, not ground truth.
- **Speed on the free plan:** a saved game is analysed in 3.7 s (p50; 11.6 s slowest of 10), and two 100-game imports ran at about 2,000 games per hour. A game saved during an import was still analysed in 6.5 s. In the browser, Stockfish replies within its move time plus about 50 ms.
- **Reliability drills:** with Stockfish missing, Lichess unreachable, or the worker killed mid-import, jobs retried or resumed with no duplicate games or findings ([docs/OPERATIONS.md](docs/OPERATIONS.md)).
- **Tests in CI:** 48 backend and evaluation tests (unit and real-Postgres integration), 4 Vitest unit tests and 5 Playwright end-to-end journeys, plus lint, type checks, a migration check and a Docker build.

## Run locally

Requires Docker, Node 20+ and [uv](https://docs.astral.sh/uv/).

```bash
docker compose up --build -d         # Postgres on 5433, API on 8010, worker
cd apps/web && npm ci && npm run dev # http://localhost:5180
```

Optional: seed the practice puzzles with `cd services/backend && uv run python -m app.seed puzzles ../../data/puzzles_subset.csv`.
Tests: `cd services/backend && uv run pytest` (needs the `db` container) and `cd apps/web && npm test && npm run e2e`.

## Limitations

- One concept so far (knight forks), done carefully rather than many done loosely.
- Finite search budgets: a finding is strong evidence, not proof, and borderline forks can be found in one run and missed in another.
- Detections are not a complete census of your mistakes; practice ratings are a provisional local scale; practice gains do not prove tournament improvement.
- Moving pieces needs a pointer or touch (react-chessboard has limited keyboard support); every other control works with the keyboard.

## Team

Built by Srikanth ([msris93197-dev](https://github.com/msris93197-dev)) and Siva prasad ([satya-siva-prasad-yanamadala](https://github.com/satya-siva-prasad-yanamadala)).

## Licence and credits

GPLv3 (see [LICENSE](LICENSE)). Third-party components and their licences: [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md).

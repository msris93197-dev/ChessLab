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

![ChessLab demo: play with typed moves, flip and take back, review a hanging piece, practise it, see progress](docs/img/demo.gif)

> Hosted on free plans: the first visit after a quiet period can take 30–60 seconds while the API wakes up. Every page starts waking it straight away, and the header shows when it is ready. The Play page works immediately, because the engine runs in your browser.

## What it does

1. **Play** Stockfish (WebAssembly, in your browser) at five strengths, or my original minimax engine. Flip the board, take back a move, or play against an optional 5 or 10 minute clock; an unfinished game survives a refresh.
2. **Analyse** every move of a game in your browser: Stockfish gives each move a class (best, good, inaccuracy, mistake, blunder), shows the better move, and gives each side an accuracy. Import your recent Lichess or Chess.com games, or upload a PGN file; a background worker checks every game for tactics.
3. **Review** verified tactical mistakes: missed forks, pins, skewers and short mates (including back-rank mates), the same tactics when your move allowed them, and hanging pieces. (Queen forks and discovered attacks are detected but switched off: their measured precision was below our 85% bar.) Each one shows the engine line that proves it and the material it wins. A mistake that fits none of these is marked "No pattern identified".
4. **Practise** the same idea on Lichess puzzles chosen for your level, then take a **blind test** (theme hidden, no hints) to see what you spot on your own.
5. **Track** an honest, per-concept practice rating for all seven ideas and your missed forks per 10 games.
6. **Keep it across devices** (optional): sign in with GitHub and your guest games, findings and ratings move into the account. Guests never have to sign in.

| Review a finding | Practise the idea |
|---|---|
| ![Review screen](docs/img/review.png) | ![Practice screen](docs/img/practice.png) |

## What we built vs. what we integrated

| Built by us | Integrated |
|---|---|
| Tactic detectors (forks, pins, skewers, discovered attacks, mates, allowed tactics, hanging pieces): rule-based candidates plus engine-verified benefit, with negative tests | Stockfish 15.1 (server) and Stockfish.js 19 (browser), GPLv3 |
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
[Elo baseline first](docs/decisions/0005-elo-baseline-before-complex-models.md) ·
[wake on visit, no scheduled ping](docs/decisions/0006-wake-on-visit-not-scheduled-ping.md) ·
[full game analysis in the browser](docs/decisions/0007-full-game-analysis-in-the-browser.md).

## Results (measured 2026-12-04; hanging pieces 2026-12-11; P16 tactics 2026-12-15 and 2026-12-22)

- **Knight-fork detector on real games:** 200 labelled positions from 667 Lichess games (9 missed forks). Across 4 evaluation runs, precision was 89–100% and recall 78–100%. With only 9 positives the intervals are wide (7 of 9 has a 95% Wilson interval of 45–94%). The labels were produced with AI and engine assistance and have not yet had a second, human review. Full report: [evaluation/RESULTS.md](evaluation/RESULTS.md).
- **Hanging pieces (measured 2026-12-11):** on 160 labelled positions from 719 Lichess games (35 hanging pieces, 4 uncertain), the detector found 34 of 35 in both runs (recall 97%, 95% CI 86–99%); its only other reports were the 4 uncertain positions, so precision is 89.5–100%. Most positives come from positions the detector had already reported; none of the 120 other positions was a hanging piece. On 377 held-out puzzles it agreed with the tag 88% of the time (precision 97%, recall about 80%). Same caveat: AI- and engine-assisted labels, no human review yet. Details in [evaluation/RESULTS.md](evaluation/RESULTS.md#part-2-hanging-pieces-forks-hanging-v1).
- **Forks by any piece (measured 2026-12-15):** 177 labelled positions from 737 Lichess games (15 missed forks, 7 uncertain). All pieces together: precision 81% (95% CI 57–93%), recall 87% (62–96%). Queen forks: 5 reports, 2 or 3 of them wrong in two runs, so queen forks are switched off (`FORK_PIECES`); knight forks 88% and 100% precision in the two runs. Details in [evaluation/RESULTS.md](evaluation/RESULTS.md) Part 3.
- **Pins, skewers, discovered attacks and mates (measured 2026-12-22):** 170 labelled positions each from the same games. Mates (missed or allowed, mate in 1 or 2): 20 labelled, all found (recall 100%, 95% CI 84–100%), precision 100% and 95% in two runs with 5 uncertain reports left out (about 80% if they were all wrong). Discovered attacks: 3 and 5 reports with a wrong one in each run, so they are switched off (`DISABLED_DETECTORS`). Pins (no positive) and skewers (1 positive, found) were too rare in these games to measure. Details in [evaluation/RESULTS.md](evaluation/RESULTS.md) Part 4.
- All P16 labels were made by an AI assistant with a deeper Stockfish search and checked again on 50 positions per idea with a different search; they have not yet had a human review.
- **Knight-fork theme agreement on 377 held-out Lichess puzzles:** 80%. The detector flagged none of the 198 non-fork puzzles (precision 100%, 95% CI 96–100%) and about 58% of the 179 knight-fork puzzles. Puzzle tags are machine-made, so this is agreement, not ground truth.
- **Speed on the free plan:** a saved game is analysed in 3.7 s (p50; 11.6 s slowest of 10), and two 100-game imports ran at about 2,000 games per hour. A game saved during an import was still analysed in 6.5 s. In the browser, Stockfish replies within its move time plus about 50 ms.
- **Release check:** 26 end-to-end journeys (`ops/release-check.cjs`: play, a typed move, resume after refresh, review with a hanging-piece finding, every move scored in the browser, a blunder with its best move and its tactic, a missed fork from a real game, practice of forks and pins, Lichess and Chess.com imports, uploads, deep links, a clean console), 26/26 on the local stack on 2026-12-23 (v1.1.0: 21/21 locally and live on 2026-12-14). Release runs are recorded in [docs/OPERATIONS.md](docs/OPERATIONS.md#release-record).
- **Reliability drills:** with Stockfish missing, Lichess unreachable, or the worker killed mid-import, jobs retried or resumed with no duplicate games or findings ([docs/OPERATIONS.md](docs/OPERATIONS.md)).
- **Tests in CI:** 208 backend tests (unit and real-Postgres integration, one of them skipped without Stockfish), 37 Vitest unit tests and 26 Playwright browser tests (including a keyboard-only game, the clock, sign-in with a mocked API, every-move analysis, analysing all games in the browser, and axe accessibility scans), plus lint, type checks, a migration check and a Docker build. 13 more Playwright tests need the full stack and run locally (imports, practice, progress, demo, and an axe scan of every page).

## Run locally

Requires Docker, Node 20+ and [uv](https://docs.astral.sh/uv/).

```bash
docker compose up --build -d         # Postgres on 5433, API on 8010, worker
cd apps/web && npm ci && npm run dev # http://localhost:5180
```

Optional: seed the practice puzzles with `cd services/backend && uv run python -m app.seed puzzles ../../data/puzzles_subset.csv`.
Tests: `cd services/backend && uv run pytest` (needs the `db` container) and `cd apps/web && npm test && npm run e2e`.

## Limitations

- Pins, skewers, and forks by a bishop or king were too rare in the labelled games to measure; the tactics your move allowed were not measured separately. Queen forks and discovered attacks are switched off (`FORK_PIECES`, `DISABLED_DETECTORS`) until a better measurement. All P16 labels still need a human review.
- Mates are reported only up to mate in 2; a longer forced mate is not named as a mate.
- A hanging piece is reported only when the opponent's best reply is the capture; a defended piece taken by a bigger piece is missed, and a capture that starts a mating attack is reported as a hanging piece.
- Finite search budgets: a finding is strong evidence, not proof, and borderline findings can be found in one run and missed in another.
- Detections are not a complete census of your mistakes; practice ratings are a provisional local scale; practice gains do not prove tournament improvement.
- Sign-in is GitHub only. Without it, your data lives in one browser and is deleted after 30 idle days.
- The board itself has no keyboard support (react-chessboard), so moves can also be typed under the board (SAN such as `Nf3` or UCI such as `g1f3`); with that, the whole app works with the keyboard only.

## Team

Built by Srikanth ([msris93197-dev](https://github.com/msris93197-dev)) and Siva prasad ([satya-siva-prasad-yanamadala](https://github.com/satya-siva-prasad-yanamadala)).

## Licence and credits

GPLv3 (see [LICENSE](LICENSE)). Third-party components and their licences: [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md).

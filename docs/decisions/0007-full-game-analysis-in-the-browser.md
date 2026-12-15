# ADR 0007: Full game analysis in the browser, verification on the server

Date: 2026-12-14 (P16.01) · Status: accepted

## Context
Today the review only reports named tactics (knight forks, hanging pieces). Players also expect every move to be scored, with each inaccuracy, mistake and blunder listed, an evaluation graph and an accuracy %. Scoring every move with Stockfish on the server would be slow: the API runs on Render's free 0.1-CPU instance, and the hanging check alone already made analysis about 3.2× slower (P15). The player's browser already runs Stockfish (stockfish.js 19.0.1, in a Web Worker) for play, at no cost to us. P16.02 to P16.17 build on the rules below, so they are fixed here before any code.

## Decision

### 1. Who computes what
- **The browser** scores every position of the game with its own Stockfish and sends the scores to the API (P16.02, P16.06 for imported games). Imported games are scored when their review is opened, or all together from the Games page while the tab stays open ("Analyse all in this browser"); the server never scores them itself.
- **The server** stores those scores after validating their shape (P16.03). It runs its own Stockfish (15.1, depth 14 / 0.5 s, as today) only on the moves it turns into a **named finding** (a fork, pin, hanging piece and so on).

### 2. Trust rule
- Browser scores only label the player's own private data: the move list, the graph and the accuracy % on their own review. Nobody else sees them, so a player who fakes them only fools themselves (the same reasoning as ADR 0001).
- Every named finding is re-checked by the server's engine before it is stored as `tactical_evidence`. A browser score never creates a finding, and a finding never cites a browser score as evidence (ADR 0003).
- If the server's check disagrees with the browser (for example the browser called a move a blunder but the server finds no tactic), the move keeps its class but gets no named tactic.
- Server-side validation of an upload:
  - the game belongs to the caller;
  - there is exactly one row per ply, `0 … plies − 1`;
  - each best move is legal in its position;
  - scores are within ±10,000 cp, and mate distances within ±250;
  - the engine name and search limit are present.
  Anything else gets 422 and nothing is stored.

### 3. Scores, winning chances and move classes
We use the formulas Lichess publishes in its open source. They are reimplemented here, and no code is copied: lila is AGPL-3.0, and the formulas are credited below.

**Scores.** All scores are stored from White's point of view. A position is scored before and after each move. A finished position is not searched:
- checkmate scores as mate 0 against the side to move;
- stalemate and other draws score as 0.

**Winning chances.** Centipawns are first clamped to ±1000. Then:

    winning_chances(cp) = 2 / (1 + exp(-0.00368208 · cp)) − 1     # −1 … +1
    win_percent(cp)     = 50 + 50 · winning_chances(cp)            # 0 … 100

Any mate score counts as ±1000 cp, with the sign of the side that mates.
- Source: scalachess `core/src/main/scala/eval.scala` (`WinPercent`, constant from lila PR 11148).

**Move class.** `loss` is the drop in winning chances for the side that moved, as `before − after` from that side's point of view.

| loss | class |
|---|---|
| ≥ 0.3 | blunder |
| ≥ 0.2 | mistake |
| ≥ 0.1 | inaccuracy |
| < 0.1 | no class (a good move) |

**Mate rules** are checked before the table. The mover's score is the centipawn score before the move for "mate created", and after the move for "mate lost".

| what happened | mover's score | class |
|---|---|---|
| Mate created (the mover now gets mated) | below −999 cp | inaccuracy |
| | below −700 cp | mistake |
| | otherwise | blunder |
| Mate lost (the mover had a forced mate and lost it) | above +999 cp | inaccuracy |
| | above +700 cp | mistake |
| | otherwise | blunder |
| Mate delayed (still mating, just slower) | | no class |

- Source: lila `modules/tree/src/main/Advice.scala`.

**Move accuracy**, from the mover's win% before and after the move:

    if after ≥ before:  100
    else:               clamp(103.1668100711649 · exp(−0.04354415386753951 · (before − after)) − 3.166924740191411 + 1, 0, 100)

The `+ 1` is Lichess's "uncertainty bonus".

**Game accuracy per player.**
- It is the mean of two values: a volatility-weighted mean and the harmonic mean of that player's move accuracies.
- Weights come from a sliding window over the game's win% values:
  - window size = `clamp((positions − 1) / 10, 2, 8)`, with integer division;
  - the weight is the window's standard deviation, clamped to 0.5 … 12.
- Source: lila `modules/analyse/src/main/AccuracyPercent.scala`.
- Lichess's maths helpers could not be checked, so two details are ChessLab's own choice: the standard deviation is the population one, and each move accuracy counts as at least 1 in the harmonic mean (so a 0 cannot divide by zero).

**Search limit:** depth 14 per position, the same depth as the server's engine. Measured in P16.02 (see OPERATIONS.md, "Full game analysis in the browser").

Unit tests (P16.02 in the browser, P16.03 on the server) pin these numbers against hand-computed examples, so a later edit cannot drift silently.

### 4. Data model
A new table, `move_evals`, holds one row per ply:

| column | meaning |
|---|---|
| `game_id` | the game (cascade delete) |
| `ply` | 0-based, as in `tactical_evidence` |
| `cp_before`, `mate_before` | score before the move, White's view; one of the two is set |
| `cp_after`, `mate_after` | score after the move, White's view |
| `best_uci` | the engine's best move in the position before |
| `move_class` | `inaccuracy` \| `mistake` \| `blunder` \| null (`class` is reserved in Python and SQL) |
| `engine` | for example `stockfish.js 19.0.1` |
| `search_limit` | JSON, for example `{"depth": 14}` |
| `source` | `browser` (the only value for now) |
| `created_at` | |

- Primary key `(game_id, ply)`.
- Re-analysis replaces a game's rows as a whole: delete and insert in one transaction, never a partial merge.
- The server computes `move_class` and the accuracies from the scores with the formulas above (`app/analysis/move_classes.py`). A body that contains a class is rejected with 422: the browser does not get a say.
- API (P16.03): `PUT /v1/games/{id}/move-evals` stores a set (limit 200 KB and 30 a minute per IP) and returns the classes and accuracy; `GET` returns the saved set, or 404 `MOVE_EVALS_NOT_FOUND`. Other people's games get 404, and "Delete my data" removes the scores with the games.
- Mistake check (P16.05):
  - saving scores that contain a mistake or blunder of the player queues one `check_mistakes` job, in the same transaction;
  - the job runs every detector on those moves only (blunders first, at most `MAX_MISTAKES_CHECKED` = 12 a game) and stores verified findings as normal `tactical_evidence`, with `origin = 'mistake'`; the whole-game scan's rows have `origin = 'scan'`, and each job replaces only its own rows;
  - it sets `move_evals.checked = true` and `move_evals.tactic` (the concept of the first detector, in `DETECTORS` order, that verified something, or null = "No pattern identified"). Mistakes over the budget are marked checked with no tactic;
  - `GET` and `PUT` return `coverage = {mistakes, checked, named}` for the player's mistakes and blunders. The review polls until `checked = mistakes`.

### 5. Shipping bar for new tactic detectors (P16.07–P16.13)
A detector is switched on only if both of these are true:
- its precision was measured on **at least 150 labelled positions**;
- the **point estimate is at least 85%**.

The 95% Wilson interval is reported next to it in `evaluation/RESULTS.md`. A detector that misses the bar ships switched off, behind its concept flag, and the Methodology page says so. Recall is reported but is not a gate.

## Alternatives considered
- **Score every move on the server.** One engine, so the scores are trusted. But at ~0.5 s per position on the free CPU, an 80-ply game is 40 s or more of worker time, the backfill would take days, and Neon would stay awake meanwhile.
- **Trust browser scores for findings too.** Faster, but a finding is evidence that feeds practice and progress, so it must come from a run we control (ADR 0003).
- **Our own thresholds and accuracy formula.** Nothing to calibrate them against. Lichess's are public, widely used and familiar to players.
- **Store only the classified moves.** Smaller, but the graph and the accuracy % need every ply.

## Consequences
- Full analysis costs the server almost nothing: it validates, stores and re-checks only the candidate findings.
- Analysis needs the page open. A player who closes the tab gets the named-tactic review only. P16.06 resumes unfinished analysis on the next visit.
- Browser scores vary with the device: a phone reaches less depth in the same time. Recording `engine` and `search_limit` on every row makes that visible, and a fixed depth keeps it repeatable.
- Accuracy numbers are close to Lichess's, but not identical: different engine versions, depths and opening handling. The Methodology page must say so (P16.15).
- Every new detector needs ≥150 labelled positions before it can ship. That is the main cost of P16.08 and P16.13.

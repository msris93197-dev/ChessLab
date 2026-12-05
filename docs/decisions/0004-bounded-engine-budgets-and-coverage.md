# ADR 0004: Bounded engine budgets, with coverage reported

Date: 2026-12-05 (records the decision taken in P8, revisited in P12) · Status: accepted

## Context
Stockfish can think forever. On Render's free instance (0.1 CPU, 512 MB shared with the API), an unbounded search would block the queue and could run out of memory. At the same time, users should not read "no missed forks" as "you made no mistakes" when the search was cut short.

## Decision
- Every engine call is bounded: depth 14 or 0.5 s per move, whichever comes first; 1 thread and a 32 MB hash; at most 3 candidates per position; lines of up to 10 plies (`app/config.py`, `app/analysis/verify.py`; frozen in `evaluation/SPEC.md`).
- Only positions with a knight-fork candidate reach the engine, so most positions cost nothing.
- Each analysis stores its limits and engine name, plus `positions_total` and `positions_analyzed`. The review screen shows "Analysed N of M of your moves with Stockfish 15.1", and an analysis stopped early is marked `partial`.
- The UI and the Methodology page say a result is "strong evidence, not proof" and that counts are detections, not a census.

## Alternatives considered
- Depth-only limits (no time cap): reproducible results on any machine, but an unlucky position can take many seconds on the free CPU.
- Time-only limits: predictable cost, but results vary even more with machine load.
- Hiding coverage: a cleaner screen, but it invites over-interpretation.

## Consequences
- Analysis is fast: about 3.7 s per saved game (p50) on the live free plan (P13.06).
- Because of the 0.5 s cap, results depend on machine speed and load: across four evaluation runs the same frozen settings found 7 to 9 of 9 labelled forks (P12.06). Results are reported as ranges.
- A future pipeline version may switch to depth-only limits for reproducibility. That needs a new `pipeline_version` and a new, untouched test set.

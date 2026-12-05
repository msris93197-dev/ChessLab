# ADR 0003: Evidence before prose

Date: 2026-12-05 (records the decision taken in P8 and P9) · Status: accepted

## Context
A coaching app is only useful if players can trust what it tells them. A tactic detector that reports false mistakes, or an explanation that invents a line, quickly destroys that trust. Language models can write fluent explanations, but they can also state moves that are illegal or wins that do not exist.

## Decision
A finding is stored only after it is verified, and its explanation is generated from the stored evidence:
1. Candidate generation by rules: a legal knight move that attacks at least two worthwhile targets (`app/analysis/forks.py`).
2. Engine verification: Stockfish must find a line that wins a forked piece and nets at least 2 pawns of material, or mates, and the fork must score at least 150 centipawns better than the move played (`verify.py`).
3. The evidence record keeps the position, both moves, the targets, the engine line, the scores, the engine limits and the pipeline version (`tactical_evidence`).
4. The explanation is a deterministic template filled only from those fields (`app/explain/templates.py`, `fork-template-v1`); the review screen replays the stored line on the board.

## Alternatives considered
- LLM-written explanations: fluent, but not reliable enough to be the source of truth. It is kept as an optional stretch step (S3) that may only reword a verified template, with guards and a fallback.
- Report every geometric fork: high recall, but most "forks" lose material or are not better than the move played.

## Consequences
- Every claim in the UI can be traced to stored data and replayed.
- Explanations are plainer than LLM text, and the detector misses some real forks whose gain needs a longer line (puzzle recall about 58%, P12.06).
- Precision was 89–100% on labelled real-game positions across four runs (P12.06).
- Changing the detector needs a new `pipeline_version`, so old and new findings are never mixed silently.

# Evaluation specification

Status: frozen protocol for the first evaluation run. Freeze thresholds and sample membership before labels are collected; record any later change as a new spec version.

## Questions and tasks

### Task A — missed knight forks in real games

At a player's decision point in a real game, did the player miss a knight fork that met the frozen engine and material criteria? The unit is one player-turn position, labelled independently of the detector. Report precision and recall against adjudicated labels, with confidence intervals, plus counts of eligible, excluded, and unresolved positions. This task evaluates real-game detection; do not infer labels from the detector's output.

### Task B — knight-fork theme agreement on held-out Lichess puzzles

At the relevant solution ply of each held-out `knight_fork` puzzle, does the position contain a knight fork under the human labelling rules? Compare detector output with independently adjudicated labels. Report agreement, precision, recall, and confusion counts. This is theme-label agreement on a puzzle pool, not evidence of real-game accuracy. Lichess puzzle themes are source annotations and are not treated as ground truth without position-level review.

## Frozen detector settings

- `MISS_THRESHOLD_CP = 150`: candidate move must exceed the played move by at least 150 centipawns, from the player's point of view under identical limits.
- `MIN_MATERIAL_GAIN = 2`: candidate line must capture a fork target and gain at least two points of material, unless it forces mate.
- `LINE_PLIES = 10`: inspect up to ten plies of the candidate principal variation.
- Stockfish search: depth 14 and 0.5 seconds per evaluation, as configured by the backend (`ANALYSIS_DEPTH`, `ANALYSIS_TIME_S`).
- Pipeline version: `forks-v1` (`app.analysis.pipeline.PIPELINE_VERSION`). Record the code revision, engine binary/version, and effective settings with every run. A change to pipeline logic or these thresholds requires a new version and a fresh evaluation.

## Dataset and sample plan

Use two disjoint samples and keep all source identifiers and sampling seeds in the run manifest.

- **Task A:** draw a reproducible sample of real-game player-turn positions from the available imported/played games. Sample positions before running or viewing detector results. Stratify by game source and phase (opening, middlegame, endgame) where metadata permits. Include detector-positive and detector-negative positions in the evaluation frame without exposing detector output to labelers. Record the frame size, sample size, seed, inclusion criteria, and exclusions before annotation. Target at least 200 positions; if the available frame is smaller, label the full frame and state that limitation.
- **Task B:** use the held-out `eval` split in `data/manifests/lichess-puzzles-2026-12-03-seed42.json`; do not draw from practice or assessment splits. The manifest reports 179 `knight_fork` eval puzzles. Include all 179 when available, at the relevant solution ply, and retain puzzle IDs, dataset version, and manifest SHA-256 in the run manifest. Do not tune the detector on this split.

For both tasks, freeze the sample list before annotation. Keep the annotator-facing positions free of detector predictions and, for Task B, hide the puzzle theme during initial labelling.

## Human labelling rules

Label each sampled position independently as `positive`, `negative`, or `uncertain`, and record a short rationale. Also record whether the position is legal and evaluable; exclude corrupt or ambiguous positions with a reason rather than silently dropping them.

A positive knight fork requires a legal move by a knight that, immediately after it is played, attacks at least two distinct enemy pieces. Kings may be one of the attacked pieces for theme presence, but Task A's material-benefit criterion requires capturing a non-king target. A pin, discovered attack, double attack by another piece, or a knight attack on only one target is not a knight fork. For Task A, the fork must be available to the player at that turn and not played in the game; the frozen engine/material criteria then determine whether it is a qualifying missed opportunity. For Task B, judge theme presence at the puzzle's relevant solution ply, not blindly from the initial puzzle tag or setup position.

Labelers must not see the detector candidate, scores, PV, or generated explanation. They may use a chessboard and legal-move tools, but no engine analysis during initial labelling. Preserve uncertainty rather than forcing a binary label. Primary metrics use resolved labels; report uncertain cases separately and provide a sensitivity range treating them as negative and positive.

## Reviewer plan

Two reviewers independently label every sampled position. A third reviewer, blinded to detector output, adjudicates disagreements and uncertain labels using the same written rules. Before the full batch, pilot 20 positions, discuss rule ambiguities, and amend the rules before freezing the final annotation guide and sample; pilot positions may be relabelled under the frozen guide. Report raw agreement and Cohen's kappa (with prevalence caveat), adjudication rate, exclusions, and the final label counts. Keep the original independent labels and adjudicated label in the released evaluation record.

## Reporting and interpretation

Publish the frozen spec version, run manifest, sample flow, metrics with 95% confidence intervals, and error examples without personally identifying game data. Keep Task A and Task B results separate. Do not describe Task B agreement as real-game accuracy or make accuracy claims from engine-generated labels alone.

## Reviewer limitations (Task A, v1 sample)

- **Sample.** 200 player turns from 667 imported Lichess games by 3 players (DrNykterstein, maia1, maia5), drawn by `evaluation/sample_positions.py` (seed 20261204) and committed before labelling (`evaluation/labels/real_positions_v1.manifest.json`). Strata: all 10 detector positives, 60 turns with an unreported knight-fork candidate, 130 random turns; at most 2 positions per game in the last two strata. Strata came from stored findings and move geometry only; the stratum file was not opened during labelling.
- **Who labelled.** All 200 labels were produced by an AI assistant (Claude), not by a human chess player, and are marked `Claude (AI, Stockfish-assisted)` in the `reviewer` column. They are not the independent human labels this spec asks for. Srikanth should review at least every `1` and `?` and a random sample of `0` labels, and record any change and its reason in `notes`.
- **How.** Each turn was checked against the written rules (docs/taxonomy.md): every legal knight move was scanned for two or more worthwhile targets independently of the detector code. The 130 turns with no such move are `0` by geometry alone. The 70 turns with a candidate were checked with Stockfish 15.1 at depth 22 (the detector uses depth 14 / 0.5 s), with 16-ply lines, no limit on the number of candidates, comparing each fork with the move played; borderline cases were then decided by hand and explained in `notes`. Because the labels use the same engine family as the detector, they are not engine-independent, and agreement with the detector may be overstated.
- **Second reviewer.** None yet: `second_reviewer_label` is empty, so there is no measured agreement (raw agreement, Cohen's kappa) and no adjudication. Planned: a human chess player labels RP-001 to RP-050 blind.
- **Labels.** 9 positive (`1`), 190 negative (`0`), 1 uncertain (`?`, RP-192: the fork wins a bishop but the engine line later gives the knight back, so the net-gain rule is borderline). `run_eval.py` counts `?` as negative; report the result with RP-192 as positive too.
- **Weighting.** Detector positives and hard turns are over-sampled. Whole-frame rates must weight each stratum by frame size / sample size (see the manifest).

## Spec v2: hanging pieces (`forks-hanging-v1`, P15.06)

Added on 2026-12-11, before the detector was run on the new sample. Tasks A and B above are unchanged.

### Task C: left a piece hanging in real games

At a player's turn in a real game, did the move played leave one of the player's pieces hanging? The unit is one player-turn position. **Label rule (the concept, docs/taxonomy.md Part 2):** `1` if the best move scores at least 200 centipawns more than the move played, the opponent's best reply captures one of the player's pieces, and after the first 6 plies of that line the player is at least 2 pawns of material down; otherwise `0`. Use `?` for borderline cases (gap near 200, material won back just after ply 6, a lone pawn as the first victim) and explain them in `notes`.

The label does **not** require the frozen rule 3 (the piece is undefended or taken by a cheaper piece). Taxonomy Part 2, section 6, documents real hanging pieces that rule 3 excludes (a defended piece taken by a more valuable piece because recapturing loses more). Those positions are labelled `1` with the tag `[rule3-limitation]` in `notes`, so the evaluation measures how often the limitation costs recall. `run_eval.py` also reports `rule_conformance`, which treats tagged positions as negative: that measures whether the code follows its own frozen rules.

### Task D: hanging-piece theme agreement on held-out Lichess puzzles

Every Lichess puzzle starts with the opponent's mistake (`setup_uci` played from `source_fen`). Did that move leave a piece hanging? Run on the held-out `eval` pool only: the 198 `hanging_piece` puzzles are positives and the 179 `knight_fork` puzzles are negatives. Report agreement with the tags, not accuracy.

### Frozen detector settings

`BLUNDER_THRESHOLD_CP = 200`, `LINE_PLIES = 6`, `MIN_LOSS = 2` (`app/analysis/hanging.py`); the cheap filter `hanging_candidate()`; Stockfish 15.1 at depth 14 / 0.5 s; pipeline `forks-hanging-v1`. A change to any of these needs a new pipeline version and a new, untouched sample.

### Sample (Task C)

Drawn by `sample_positions.py --concept hanging_piece` (seed 20261211) from the player turns of the imported Lichess games with a `forks-hanging-v1` run, and committed before labelling (`labels/hanging_positions_v1.manifest.json`). 160 turns in four strata: 40 of the 151 detector positives, 40 turns that pass the cheap filter but were not reported (`hard`), 30 turns where the opponent can take a non-pawn piece that the filter rejects (`contact`, where rule-3 misses would show up), and 50 random turns; at most 2 per game outside the positives. The stratum file is not opened during labelling.

### Labelling (Task C)

`label_assist_hanging.py` computes, for each turn, the facts the label rule needs with Stockfish 15.1 at **depth 20** with no time limit, deeper than the detector, without importing the detector code. The labeller reads these facts and the line, decides each label, and reviews every suggested `?` by hand. As with Task A, the labels were produced by an AI assistant (Claude) with Stockfish assistance and are marked so in the `reviewer` column; they are not independent human labels, and they share an engine family with the detector. A human review of every `1` and `?` and a random sample of `0` labels is still to be done.

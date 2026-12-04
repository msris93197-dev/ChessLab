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

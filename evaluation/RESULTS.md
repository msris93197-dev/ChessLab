# Evaluation results — `forks-v1`

Run date: 2026-12-04  
Engine: Stockfish 15.1, depth 14, 0.5 s per move, 1 thread, 32 MB hash  
Frozen thresholds: `MISS_THRESHOLD_CP=150`, `MIN_MATERIAL_GAIN=2`, `LINE_PLIES=10`

These are the saved first-run outputs. They describe the evaluated samples and are not a claim of general detector accuracy. No detector logic or threshold was changed after this run. Any future logic or threshold change must use a new pipeline version and a new, untouched test set; these samples must not be reused to tune and then claim final performance.

## Task A: missed knight forks in real games

Source report: `reports/real-games-forks-v1-2026-12-04.json`. The sample contains 200 player-turn positions from 667 imported Lichess games by three players. Sampling used seed `20261204` and oversampled detector-positive and hard-negative strata: 130 random, 60 hard, and all 10 detector-positive positions. The sample manifest is `labels/real_positions_v1.manifest.json`.

| Measure | Result |
| --- | ---: |
| True positives / false positives / false negatives / true negatives | 7 / 0 / 2 / 191 |
| Precision | 100% (95% Wilson CI 64.6–100%) |
| Recall | 77.8% (95% Wilson CI 45.3–93.7%) |
| Evaluated positions | 200 |

These raw rates are unweighted sample metrics. Because the strata were sampled at different rates, they do not estimate population precision or recall. The real-game labels were produced by an AI assistant with Stockfish assistance; they were not independent human labels. A human second review and adjudication have not been completed. The report treats the single uncertain label as negative; the label manifest recommends reporting it as positive too for sensitivity analysis. The confidence intervals do not account for stratified sampling, label uncertainty, or dependence between turns from the same games.

### Error review

There were no false positives in this run. Both false negatives were reviewed from the saved label notes:

- **RP-012 — false negative; provisional classification: threshold/spec choice.** The label says Nf6+ forks the king and rook, and Nxe8 wins the exchange, changing a lost position to equal. The detector requires a net material gain of at least two points or forced mate, plus the 150 cp comparison. The notes suggest the current benefit threshold may reject this kind of exchange win. The exact rejection point has not been replayed and confirmed; this is not yet a confirmed detector bug or label mistake.
- **RP-116 — false negative; provisional classification: threshold/spec choice.** The label says ...Ng3 forks the rook and bishop, and ...Nxh1 wins the exchange, changing a lost position to equal. This has the same likely threshold/spec mismatch. The exact rejection point has not been replayed and confirmed; this is not yet a confirmed detector bug or label mistake.

Do not alter the thresholds based on these same positions and then report this sample as an independent evaluation. Confirming the classification requires a trace of candidate generation and each verification condition on both positions. If the intended definition excludes exchange wins that fail the net-material criterion, relabeling or adjudication may instead identify a label/spec mismatch.

## Task B: Lichess puzzle theme agreement

Source report: `reports/puzzles-forks-v1-2026-12-04.json`. The runner processed **377** rows in the `eval` pool across themes, rather than the 179 knight-fork rows specified in `SPEC.md`. Therefore this result is broad agreement with the knight-fork theme across the mixed eval pool, not the planned knight-fork-only evaluation.

| Measure | Result |
| --- | ---: |
| True positives / false positives / false negatives / true negatives | 105 / 0 / 74 / 198 |
| Overall theme agreement | 80.4% (303/377) |
| Precision against theme tag | 100% (95% Wilson CI 96.5–100%) |
| Recall against theme tag | 58.7% (95% Wilson CI 51.3–65.6%) |
| Evaluated eval-pool rows | 377 |

Lichess puzzle themes are machine-generated annotations, not independently adjudicated truth. The mixed-theme result does not satisfy the frozen Task B plan; rerun or filter to exactly the frozen knight-fork eval sample before making a knight-fork-only claim. Keep that corrected result clearly identified as a new analysis of the same held-out pool, and do not use it to tune thresholds.

## Limitations and next review

- Task A has only nine positive labels according to the report confusion counts, producing a wide recall interval. Its metrics are not population-weighted.
- The label file records AI-assisted labels and no second-review labels. Human blind review and disagreement adjudication remain outstanding; until then, the Task A metrics are provisional.
- Both tasks use Stockfish, so the labels and detector are not fully independent of the same engine family.
- Task B's saved result includes 377 mixed-theme rows, not the planned 179 knight-fork rows. Lichess tags can be incomplete or incorrect, so report theme agreement rather than ground-truth accuracy.
- Search depth/time limits, candidate caps, and line truncation can miss tactical ideas. False negatives may arise from search or candidate-generation limits as well as the benefit threshold.
- A confirmed logic fix requires a new pipeline version and a future evaluation on a new, untouched test set. Do not retune on these evaluated positions.

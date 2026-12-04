# Evaluation results — `forks-v1`

Run date: 2026-12-04  
Engine: Stockfish 15.1, depth 14, 0.5 s per move, 1 thread, 32 MB hash  
Frozen thresholds: `MISS_THRESHOLD_CP=150`, `MIN_MATERIAL_GAIN=2`, `LINE_PLIES=10`

These are the saved first-run outputs. They describe the evaluated samples and are not a claim of general detector accuracy. No detector logic or threshold was changed after this run. Any future logic or threshold change must use a new pipeline version and a new, untouched test set; these samples must not be reused to tune and then claim final performance.

## Runs

The same frozen code, labels and settings were run several times, in the Compose `worker` container, on two laptops:

| Report | Machine | Task |
| --- | --- | --- |
| `reports/real-games-forks-v1-2026-12-04.json` | Siva prasad's laptop | A |
| `reports/real-games-forks-v1-2026-12-04-rerun1.json`, `-rerun2.json`, `-rerun3.json` | Srikanth's laptop (12 logical CPUs) | A |
| `reports/puzzles-forks-v1-2026-12-04.json` | Siva prasad's laptop | B |
| `reports/puzzles-forks-v1-2026-12-04-rerun1.json` | Srikanth's laptop | B |

The runs do not give identical answers. The engine stops at depth 14 **or** after 0.5 s per move, whichever comes first, so the depth it reaches depends on machine speed and load, and a few borderline positions flip between runs. This is a property of the frozen settings, not a code change, so all runs are reported.

## Task A: missed knight forks in real games

The sample contains 200 player-turn positions from 667 imported Lichess games by three players. Sampling used seed `20261204` and oversampled detector-positive and hard-negative strata: 130 random, 60 hard, and all 10 detector-positive positions. The sample manifest is `labels/real_positions_v1.manifest.json`. Labels: 9 positive, 190 negative, 1 uncertain (RP-192); the uncertain label is scored as negative.

| Run | TP / FP / FN / TN | Precision (95% Wilson CI) | Recall (95% Wilson CI) | Errors |
| --- | --- | ---: | ---: | --- |
| Siva prasad's laptop | 7 / 0 / 2 / 191 | 100% (64.6–100%) | 77.8% (45.3–93.7%) | FN RP-012, RP-116 |
| Srikanth's laptop, rerun 1 | 9 / 0 / 0 / 191 | 100% (70.1–100%) | 100% (70.1–100%) | none |
| Srikanth's laptop, rerun 2 | 8 / 1 / 1 / 190 | 88.9% (56.5–98.0%) | 88.9% (56.5–98.0%) | FN RP-012, FP RP-192 |
| Srikanth's laptop, rerun 3 | 8 / 0 / 1 / 191 | 100% (67.6–100%) | 88.9% (56.5–98.0%) | FN RP-109 |

**Summary across runs:** the detector found 7 to 9 of the 9 labelled missed forks (recall 78–100%) and made 0 or 1 wrong report (precision 89–100%). With only 9 positives, every interval is wide.

Treating RP-192 as positive instead (sensitivity check): there are 10 positives, and the recall range becomes 70–90%. In rerun 2, the RP-192 report is then a true positive, which raises precision to 100%.

These are unweighted sample metrics. Because the strata were sampled at different rates, they do not estimate population precision or recall. The real-game labels were produced by an AI assistant with Stockfish assistance; they were not independent human labels. A human second review and adjudication have not been completed. The confidence intervals do not account for stratified sampling, label uncertainty, run-to-run variation, or dependence between turns from the same games.

### Error review

Every position the detector reported during the original game analysis (the 10 stored `forks-v1` findings in the sample) is labelled `1` or `?`, and the only false positive in any run was RP-192 (the uncertain label).

- **RP-012, RP-109, RP-116 — false negatives; classification: search budget (time limit), not a threshold or label problem.** Each was found by the detector during the original game analysis and in at least one evaluation run, under the same frozen thresholds. In a separate check on Srikanth's laptop, RP-012 and RP-116 were detected in 6 of 6 repeated calls. The misses happen when the 0.5 s limit stops the search before depth 14 and the shallower line does not show the material gain. (An earlier draft of this file classified RP-012 and RP-116 as a threshold/spec choice. The reruns show that the thresholds accept both positions.)
- **RP-192 — reported in 1 of 4 runs; label uncertain.** Nd6+ wins the bishop, but the engine line later gives the knight back, so whether it meets the 2-point material rule depends on how deep the search goes. In a repeated-call check it was detected 3 times out of 6. This is a genuinely borderline position; it needs human adjudication.

Do not change the thresholds or the time limit based on these same positions and then report this sample as an independent evaluation. If a later pipeline version uses a depth-only limit to make results reproducible, it needs a new pipeline version and a new, untouched test set.

## Task B: Lichess puzzle theme agreement

The runner processed **377** rows in the held-out `eval` pool: all 179 `knight_fork` puzzles plus 198 puzzles with other themes. `SPEC.md` planned only the 179 knight-fork rows; the other 198 rows give the negatives needed to measure precision. Report this as agreement on the mixed eval pool.

| Run | TP / FP / FN / TN | Agreement | Precision against tag (95% CI) | Recall against tag (95% CI) |
| --- | --- | ---: | ---: | ---: |
| Siva prasad's laptop | 105 / 0 / 74 / 198 | 80.4% (303/377) | 100% (96.5–100%) | 58.7% (51.3–65.6%) |
| Srikanth's laptop, rerun 1 | 104 / 0 / 75 / 198 | 80.1% (302/377) | 100% (96.4–100%) | 58.1% (50.8–65.1%) |

Task B is stable across runs (one puzzle differs). Lichess puzzle themes are machine-generated annotations, not independently adjudicated truth. The detector reports a fork only when it can verify the material gain within the frozen limits, so puzzles whose gain needs a longer line (or whose tagged fork is not at the starting position) can be missed. The 74–75 misses have not yet been studied puzzle by puzzle.

## Limitations and next review

- Task A has only nine positive labels, producing wide intervals. Its metrics are not population-weighted.
- Results vary between runs and machines because of the 0.5 s per-move time limit (Task A: 7–9 true positives, 0–1 false positives across 4 runs). Quote the range, not a single run.
- The label file records AI-assisted labels and no second-review labels. Human blind review and disagreement adjudication remain outstanding; until then, the Task A metrics are provisional.
- Both tasks use Stockfish, so the labels and detector are not fully independent of the same engine family.
- Task B's result includes 377 mixed-theme rows, not the planned 179 knight-fork rows. Lichess tags can be incomplete or incorrect, so report theme agreement rather than ground-truth accuracy.
- Search depth/time limits, candidate caps, and line truncation can miss tactical ideas.
- A confirmed logic or setting change requires a new pipeline version and a future evaluation on a new, untouched test set. Do not retune on these evaluated positions.

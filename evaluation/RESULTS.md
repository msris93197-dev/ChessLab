# Evaluation results

- **Part 1: missed knight forks** (`forks-v1`, 2026-12-04): Tasks A and B.
- **Part 2: hanging pieces** (`forks-hanging-v1`, 2026-12-11, P15.06): Tasks C and D, [below](#part-2-hanging-pieces-forks-hanging-v1).

# Part 1: missed knight forks (`forks-v1`)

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

# Part 2: hanging pieces (`forks-hanging-v1`)

Run date: 2026-12-11  
Engine: Stockfish 15.1, depth 14, 0.5 s per move, 1 thread, 32 MB hash (the detector's own limits)  
Frozen settings: `BLUNDER_THRESHOLD_CP=200`, `LINE_PLIES=6`, `MIN_LOSS=2`, cheap filter `hanging_candidate()` (docs/taxonomy.md Part 2)  
Protocol: `SPEC.md`, "Spec v2". No detector rule or threshold was changed after these runs.

| Report | Machine | Task |
| --- | --- | --- |
| `reports/real-games-hanging-forks-hanging-v1-2026-12-11.json`, `-rerun1.json` | Srikanth's laptop, Compose `api` container | C |
| `reports/puzzles-hanging-forks-hanging-v1-2026-12-11.json`, `-rerun1.json` | Srikanth's laptop, Compose `api` container | D |

## Task C: left a piece hanging in real games

**Sample.** 160 player turns from 719 imported Lichess games by three players (DrNykterstein, maia1, maia5), seed `20261211`, frozen before labelling (`labels/hanging_positions_v1.manifest.json`). Strata: 40 of the 151 detector positives, 40 turns that pass the cheap filter but were not reported, 30 turns where the opponent can take a non-pawn piece that the filter rejects, and 50 random turns.

**Labels.** 35 positive, 121 negative, 4 uncertain. Each label was decided from a depth-20 Stockfish worksheet (`labels/hanging_positions_v1.engine.csv`, made by `label_assist_hanging.py`, which does not use the detector code), with every borderline case reviewed by hand and explained in `notes`. The labels were produced by an AI assistant (Claude) with Stockfish assistance, not by an independent human; see the caveats below.

| Run | TP / FP / FN / TN | Precision (95% Wilson CI) | Recall (95% Wilson CI) |
| --- | --- | ---: | ---: |
| Run 1 | 34 / 4 / 1 / 121 | 89.5% (75.9–95.8%) | 97.1% (85.5–99.5%) |
| Rerun 1 | 34 / 4 / 1 / 121 | 89.5% (75.9–95.8%) | 97.1% (85.5–99.5%) |

Both runs gave the same answer for every position.

**Sensitivity check.** The 4 "false positives" are exactly the 4 uncertain labels (HP-015, HP-047, HP-142, HP-156), which the runner scores as negative. Scored as positive instead: 38 / 0 / 1 / 121, **precision 100% (90.8–100%)** and recall 97.4% (86.8–99.5%). Quote the range: **precision 89.5–100%, recall about 97%**.

**What the recall number does and does not show.** Almost all labelled positives come from the detector-positive stratum, so recall here mostly measures whether the detector finds again what it found before. The stronger evidence about misses is the other 120 turns: none of the 40 filter-passing turns, 30 contact turns or 50 random turns was labelled a hanging piece (0 of 120; 95% upper bound 3.1% per sampled turn; per stratum 8.8%, 11.4% and 7.1%). These are unweighted sample metrics: the strata were sampled at very different rates (frame sizes 151 / 2,113 / 5,239 / 14,899), so they do not estimate population precision or recall.

**Rule-3 limitation (taxonomy Part 2, section 6).** No labelled positive was a defended piece taken by a more valuable piece, including in the 30-turn contact stratum built to catch them, so `rule_conformance` equals the main result. The limitation exists (the taxonomy example is real) but was not observed in this sample; with 0 of 30 contact turns, its rate there is below about 11% (95% upper bound).

### Error review

- **HP-015, HP-156 (uncertain, reported).** The move is a capture that starts an even rook trade (...Rxe1 Rxe1, ...Rxe8 Rxe8+); the material is lost afterwards to a back-rank mate. The rook really is taken undefended, so the rules accept it, but the lesson is "back-rank mate", not "hanging piece". Mates are a separate concept (P16.11).
- **HP-047 (uncertain, reported).** Qe6 allows ...Bxg2+ Rxg2 Qxg2#: the capture of a defended rook by a cheaper bishop is the start of a mate. Same issue.
- **HP-142 (uncertain, reported).** ...Qxd1 Raxd1 is an even queen trade the player started; the 2-pawn loss appears later in the line. A borderline "trade, then lose material" case.
- **HP-092 (missed).** ...Nxd3+ Bxd3 loses a knight for a pawn; the label and the original game analysis both say hanging piece. With a fresh engine the detector finds it 6 times out of 6 (gap 245). In the evaluation runner, which reuses one engine for all positions, the hash from earlier positions changes the search and the gap comes out at **199**, one centipawn under the threshold. Classification: search budget and engine state, like the knight-fork misses in Part 1; not a rule or label problem.
- **HP-033 (detector positive in the original game analysis, labelled 0, not reported in either run).** At depth 20 the opponent's best reply is the check ...Qd2+ before ...Qxd1+, so the punishment does not start with a capture and the turn is out of scope. Shows that a borderline finding can appear in one analysis and not another.

## Task D: hanging-piece theme agreement on held-out Lichess puzzles

Every Lichess puzzle starts with the opponent's mistake (`setup_uci` from `source_fen`); the detector judges that move. Held-out `eval` pool only: 198 `hanging_piece` puzzles (positives) and 179 `knight_fork` puzzles (negatives), 377 in all.

| Run | TP / FP / FN / TN | Agreement | Precision against tag (95% CI) | Recall against tag (95% CI) |
| --- | --- | ---: | ---: | ---: |
| Run 1 | 157 / 5 / 41 / 174 | 87.8% (331/377) | 96.9% (93.0–98.7%) | 79.3% (73.1–84.4%) |
| Rerun 1 | 160 / 5 / 38 / 174 | 88.6% (334/377) | 97.0% (93.1–98.7%) | 80.8% (74.8–85.7%) |

**The 5 reports on knight-fork puzzles** are the same in both runs (7rIKa, LGTTs, RTGmY, eajtC, xc554). Two of them also carry Lichess's `hangingPiece` theme, so the tag itself agrees there is a hanging piece; `prepare_puzzles.py` gives each puzzle one concept and a knight fork takes priority, so they count as negatives here.

**The 41 missed hanging-piece puzzles (run 1)** were classified in a separate run: all 41 passed the cheap filter, so the filter caused no misses. The engine rules rejected them: 27 because the side was less than 2 pawns down after 6 plies (often the setup move itself captured something, or the material comes back later in the line), 13 because the gap was under 200 centipawns (for example the position was already lost, or the alternative was not much better), and 1 because the engine's best reply was not a capture.

Lichess themes are machine-generated, so this is agreement with the tags, not accuracy.

## Limitations (Part 2)

- The Task C labels were produced by an AI assistant with Stockfish at depth 20. They are not independent human labels, there is no second reviewer, and labels and detector share an engine family, so agreement may be overstated. **To do:** a human review of every `1` and `?` label and a random sample of `0` labels, recorded in `second_reviewer_label`.
- Task C positives come almost entirely from detector positives; recall outside them rests on 0 positives in 120 other turns.
- The metrics are not population-weighted and the intervals ignore stratification, label uncertainty and dependence between turns of the same game.
- Borderline positions can change between runs and between the original analysis and the evaluation (HP-092 at gap 199, HP-033), because of the 0.5 s time limit and engine hash state.
- Mating attacks that begin with a capture (HP-015, HP-047, HP-156) are reported as hanging pieces. They should move to the mate concept when P16.11 exists; that is a rule change and needs a new pipeline version and a new sample.
- Do not retune thresholds on these samples and then report them as an independent evaluation.

# Part 3: forks by any piece (`forks-any-hanging-v1`, P16.08)

Protocol: `SPEC.md`, "Spec v3". Filled in from the reports; no detector rule was changed after seeing them.

Run date: 2026-12-15  
Engine: Stockfish 15.1, depth 14, 0.5 s per move (the detector's own limits)  
Sample: `labels/fork_positions_v1.csv` (177 positions from 737 imported Lichess games of three players; strata in `fork_positions_v1.manifest.json`: all 27 detector positives, 18 hard negatives each for pawn, knight, bishop, rook and queen, 60 random; no king candidate existed, so `hard-king` is empty)  
Labels: 15 positive, 155 negative, 7 uncertain; labelled by an AI assistant with Stockfish 15.1 at depth 20 (`reviewer` = "AI, Stockfish-assisted"); second pass on 50 random positions (`labels/fork_positions_v1.second.csv`, seed 20261216) by the same AI with a different method: raw agreement 49/50 (98%), Cohen's kappa 0.82 (three classes; 0.79 with `?` as 0). Not a human review: see below

| Report | Machine | Task |
| --- | --- | --- |
| `reports/real-games-fork-forks-any-hanging-v1-2026-12-15.json`, `-rerun1.json` | local Docker (API image), Windows 11 host | E |

**How the labels were made.** A script independent of the detector code (it does not import `app.analysis`) listed every legal move of every piece that meets the Part 3 target rules (no cap of 3 candidates), searched each one and the move played with Stockfish at depth 20 (`root_moves`), and applied the rule in Spec v3: capture of a forked non-king target and a net gain of at least 2 pawns within 10 plies (or forced mate), and a gap of at least 150 cp. The borderline rule was fixed before the run: `?` when the deciding candidate's gap is within 30 cp of 150 or the verdict changes at depth 24. Every row where the label differed from the worksheet's suggestion (`fork_positions_v1.engine.csv`) was checked again by hand; every `?` and every disagreement is explained in `notes`. The strata file was not opened during labelling.

**Scan cost** (backfill of 840 local games with 3 workers): 3.03 s per game on average, p90 6.30 s (`forks-hanging-v1`: 1.06 s, p90 2.34 s). Forks found on the same games: 29 (`forks-hanging-v1`: 11).

## Task E: missed forks in real games

Primary metrics use the resolved labels (the 7 `?` rows left out, as in Parts 1 and 2); the range shows precision with `?` scored as negative and as positive. Run 1 / rerun 1.

| Forking piece | Reports | Precision (95% CI) | Labelled positives | Recall (95% CI) | Precision range (`?` as 0 / 1) | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| all pieces | 16 / 16 | 81% (57–93%) / 81% | 15 | 87% (62–96%) / 87% | 65–85% / 65–85% | — |
| pawn | 2 / 2 | 100% (34–100%) / 100% | 3 | 67% / 67% | 100% / 100% | too few; all correct → on |
| knight | 8 / 8 | 88% (53–98%) / 100% (68–100%) | 8 | 88% / 100% | 70–90% / 80–100% | too few; see below |
| bishop | 0 / 0 | — | 0 | — | — | too few (no reports) → on, unmeasured |
| rook | 1 / 1 | 100% / 100% | 1 | 100% / 100% | 100% / 100% | too few; all correct → on |
| queen | 5 / 5 | 60% (23–88%) / 40% (12–77%) | 3 | 100% / 67% | 43–71% / 29–57% | too few and not all correct → **off** |
| king | 0 / 0 | — | 0 | — | — | too few (no reports) → on, unmeasured |

**Queen: off.** `FORK_PIECES` default is now `pawn,knight,bishop,rook,king` (`app/config.py`); set the same on Render. Both queen false positives in run 1 (FK-008, FK-110) are positions where the move played also forces mate: at depth 14 the detector sees the fork's mate but not the played move's, so the gap looks huge. FK-174 (rerun only) has a gap of 166 at depth 14 but 98 at depth 20.

**Knight: decision pending human review.** (The second pass agrees that FK-125 is not a missed fork.) With fewer than 10 resolved reports, the rule keeps a piece on only if every report is correct. Run 1 has one wrong knight report (FK-125) and rerun 1 has none, so the rule gives "off" for run 1 and "on" for rerun 1. Precision is at or above 85% in both runs on the resolved labels (88% and 100%), and Part 1 measured knight forks alone with no resolved false positive. The decision depends on FK-125 and on the two uncertain knight rows (FK-117, FK-138), so it is left to the human review below. Until then knights stay on.

### Second pass (agreement check)

The 50 positions of `fork_positions_v1.second.csv` were labelled again without looking at the first labels, by a separately written script (the rules re-implemented from the rule text) using a fixed time per move (3 s, re-checked at 6 s) and a fresh engine per position, instead of depth 20/24. `?` when the gap is within 30 cp of 150 or the 3 s and 6 s verdicts differ. The second labels are in `second_reviewer_label`.

| First \ second | 1 | 0 | ? |
| --- | --- | --- | --- |
| 1 | 2 | 0 | 0 |
| 0 | 0 | 47 | 0 |
| ? | 1 | 0 | 0 |

One disagreement, FK-056 (first `?`, second `1`): the second pass did not find that the played Rd8+ also forces mate, which the depth-24 search did. Adjudicated as `?` (unchanged), reason in `notes`. Kappa is lower than raw agreement because only 2–3 of the 50 positions are positive. This is a check of how stable the labels are under a different search, not agreement between two people: both passes were made by the same AI with the same engine family, and the labeller had seen a few disputed rows (such as FK-125 and FK-117) during the first pass.

### Error review

- **FK-008 (queen, label 0, run 1 and rerun).** ...Qd3+ forks Kb1 and Bd5, but the played ...a5 also mates at depth 20 (mate in 21 against mate in 9: gap 12). The detector at depth 14 scores the played move +12, so it reports a gap of 1,727. Label correct by the rule; the detector's depth is the cause.
- **FK-110 (queen, label 0, both runs).** Same pattern: ...Qe3+ mates in 5, the played ...Nxg3 mates in 9–10 at depth 20 (gap 5); at depth 14 it is +17.
- **FK-125 (knight, label 0, run 1 only).** ...Nf2 attacks Qd1 and Rh1. The detector's depth-14 line is 7. Nc2 Nxd1, winning the queen; at depth 20 and 24 White plays 7. Ne6 and Black's gain comes from ...Bxa1, not from a forked piece, so the rule is not met. Depth-dependent.
- **FK-174 (queen, label 0, rerun only).** Qh6+ forks Kg7 and Rc1; gap 166 at depth 14 but 98 at depth 20.
- **FK-046 (knight, label 1, missed in run 1, found in rerun).** Nxf2 forks Rd1 and Qd3 (gain 3, gap 217). Run-to-run variation at depth 14.
- **FK-055 (pawn, label 1, missed in both runs).** e5 forks Bd6 and Nf6 (gain 2, gap 217 at depth 20). Gain exactly at the threshold, so a shallower line can miss it.
- **FK-066 (queen, label 1, missed in rerun).** Qa4+ forks Ke8 and the undefended Bb4 (gain 3–4, gap above 500). Run-to-run variation.
- **Uncertain rows reported by the detector:** FK-056 and FK-060 (queen; the fork mates, but the played move is already winning and also mates at depth 24; FK-060 is a missed mate in one), FK-117 and FK-138 (knight; gaps 152–182, verdict changes at depth 24). FK-003, FK-007 and FK-077 are uncertain and not reported.

## Task F: puzzle agreement per piece

Run 2026-12-22 on the P16.14 puzzle subset (`lichess-puzzles-2026-12-22-seed42`), the 1,338 held-out `eval` puzzles of every concept: does the scan's fork check find a beneficial fork in the puzzle position (after the setup move), against the Lichess `fork` theme? Report: `reports/puzzles-fork-forks-any-hanging-v1-2026-12-22.json` (one run). All six pieces are checked here, the queen included, so the queen row can be measured again. Per piece, a fork puzzle belongs to the piece that makes the first solving move; a report on a non-fork puzzle counts for the forking piece the detector names.

| Forking piece | Fork puzzles (theme) | Reports | Precision (95% CI) | Recall (95% CI) |
| --- | --- | --- | --- | --- |
| all pieces | 200 | 169 | 50% (43–58%) | 42% (36–49%) |
| pawn | 20 | 5 | 80% (38–96%) | 20% (8–42%) |
| knight | 56 | 94 | 44% (34–54%) | 73% (60–83%) |
| bishop | 18 | 14 | 50% (27–73%) | 39% (20–61%) |
| rook | 43 | 14 | 29% (12–55%) | 9% (4–22%) |
| queen | 61 | 41 | 68% (53–80%) | 46% (34–58%) |
| king | 2 | 1 | 100% (21–100%) | 50% (9–91%) |

Lichess themes are machine-made, so this is agreement, not accuracy: a "false positive" is often a real fork in a puzzle whose tag is another idea (a puzzle goes to one concept only, P16.14), and a "false negative" is often a fork the puzzle reaches only after several moves, which a one-move check cannot see. The decisions in Task E (real games, labelled) stand; these numbers do not change them.

## Limitations (Part 3)

- The labels were made by an AI assistant with Stockfish, not by a human, and the labels and the detector use the same engine (deeper for the labels). Agreement may be overstated. The second pass was made by the same AI with a different method, so it is not an independent second reviewer. **To do:** a human review of every `1` and `?` and a sample of `0` labels, recorded in `notes`.
- Strata are over-sampled; metrics are not population-weighted.
- Pieces with few reports have wide intervals. Bishop and king have no reports at all in this sample: they stay on but are unmeasured.
- Run-to-run variation at depth 14 changes which knight and queen rows are reported (two runs differ on 4 rows).

# Part 4: pins, skewers, discovered attacks and mates (P16.13)

Protocol: `SPEC.md`, "Spec v4" (in the repository before any sample was drawn). Filled in from the reports; no detector rule was changed after seeing them.

Run date: 2026-12-22  
Engine: Stockfish 15.1, depth 14, 0.5 s per move (the detectors' own limits)  
Detector code: `services/backend/app/analysis/` as in the P16.12 commit plus the P16.13 switch (`DISABLED_DETECTORS`); `run_eval.py` runs each detector even when it is switched off. Unchanged between sampling, labelling and scoring.  
Frame: player turns of 737 imported Lichess games of three players (`DrNykterstein`, `maia5`, `maia1`) with a succeeded `forks-any-hanging-v1` run (22,630 turns)

| Concept | Sample (positions) | Labels 1 / 0 / ? | Labelled by | Second pass (n, agreement, kappa) | Report |
| --- | --- | --- | --- | --- | --- |
| pin | `labels/pin_positions_v1.csv` (170: 110 candidate of 7,876, 60 random) | 0 / 169 / 1 | AI, Stockfish-assisted | 50, 49/50, not meaningful (no positive in either pass) | `reports/real-games-pin-forks-any-hanging-v1-2026-12-22.json`, `-rerun1.json` |
| skewer | `labels/skewer_positions_v1.csv` (170: 110 candidate of 2,652, 60 random) | 1 / 169 / 0 | AI, Stockfish-assisted | 50, 50/50, 1.00 | `reports/real-games-skewer-…-2026-12-22.json`, `-rerun1.json` |
| discovered_attack | `labels/discovered_positions_v1.csv` (170: 110 candidate of 329, 60 random) | 3 / 165 / 2 | AI, Stockfish-assisted | 50, 49/50, 0.66 | `reports/real-games-discovered_attack-…-2026-12-22.json`, `-rerun1.json` |
| mate | `labels/mate_positions_v1.csv` (170: 110 candidate of 368, 60 random) | 20 / 145 / 5 | AI, Stockfish-assisted | 50, 48/50, 0.80 (0.88 with `?` as 0) | `reports/real-games-mate-…-2026-12-22.json`, `-rerun1.json` |

All reports were made on the local Docker stack (API image) on a Windows 11 host. The sample files `*_positions_v1.csv`, manifests and strata were drawn with `sample_positions.py --hard 110 --random 60 --seed 20261216`; the strata files were not opened during labelling.

**How the labels were made.** As in Part 3: a script independent of the detector code (it does not import `app.analysis`) re-implemented the rules of taxonomy Parts 4 to 6. For pins, skewers and discovered attacks it listed every legal move with the geometry (no cap of 3 candidates), searched each candidate and the move played with Stockfish at depth 20 (`root_moves`), and applied Spec v4: the line captures a piece to win (followed when it moves) with a net gain of at least 2 pawns within 10 plies, or forces mate, and the gap is at least 150 cp. For mates it applied Part 6 (missed or allowed mate in 1 or 2, the line replayed to checkmate, a slower mate is not a miss, an already lost position is not "allowed"). Borderline rule, fixed before the run: `?` when the deciding gap is within 30 cp of 150 or the verdict changes at depth 24; for mates also when the deciding mate is not seen at depth 14 (Spec v4: "a mate the engine finds only at depth 20"). The geometry was first checked against every test and real example of taxonomy Parts 4 and 5. The engine worksheets (`*.engine.csv`, `label_assist_tactic.py`) were compared row by row; every `?`, every disagreement with `suggested` and every adjudication is explained in `notes`.

**Changed labels.** Four mate rows were changed from 0 to `?` before the run-1 reports were read (MT-015, MT-016, MT-024, MT-158: the move played allows mate in 1, but the position was already lost to a forced mate the engine sees only at depth 20 or deeper, so the move may not have "allowed" it). One more, MT-105, was changed from 0 to `?` **after** reading the run-1 report, by the same rule (the move played keeps a mate in 11 that Stockfish does not find at depth 14 or, with a clear hash, at depth 20). The rerun uses the final labels. The primary metrics below do not depend on these changes (`?` rows are left out); the precision range does.

## Task G: real games

Primary metrics use the resolved labels (the `?` rows left out, as in Parts 1 to 3); the range shows precision with `?` scored as negative and as positive. Run 1 / rerun 1. Intervals are Wilson 95%.

| Concept | Reports | Precision (95% CI) | Labelled positives | Recall (95% CI) | Precision range (`?` as 0 / 1) | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| pin | 0 / 0 | — | 0 | — | — | too few (no reports) → on, unmeasured |
| skewer | 1 / 1 | 100% (21–100%) / 100% | 1 | 100% / 100% | 100% / 100% | too few; all correct → on |
| discovered_attack | 3 / 5 | 50% (9–91%) / 67% (21–94%) | 3 | 33% (6–79%) / 67% (21–94%) | 33–67% / 40–80% | too few and not all correct → **off** |
| mate (incl. back rank) | 25 / 26 | 100% (84–100%) / 95% (77–99%) | 20 (2 missed, 18 allowed) | 100% (84–100%) / 100% | 80–100% / 77–96% | at least 10 reports, above 85% → on; see below |

**Discovered attacks: off.** `DISABLED_DETECTORS` default is now `discovered_attack` (`app/config.py`); set the same on Render. With fewer than 10 reports the rule keeps a concept on only if every report is correct, and each run has a wrong report (DA-126 in run 1, DA-147 in rerun 1). The allowed direction (P16.12) is switched off with it.

**Mates: on, pending a human review of the five `?` rows.** The resolved precision is 100% and 95%, but every `?` row is a report (MT-016, MT-024, MT-052, MT-105, MT-158), so if all of them were wrong the precision would be 80% / 77%, below the bar. All five are positions where the depth-14 search misses a deep forced mate: either the position before the move was already lost, or the move played still mates more slowly.

**Pins and skewers: on, but practically unmeasured.** No pin and one skewer were missed in 340 sampled turns (220 of them with a candidate), so the samples cannot measure these detectors. Their explanations still need the engine's confirmation, like every other concept.

### Second pass (agreement check)

The 50 positions per concept of `*_positions_v1.second.csv` (drawn at random, seed 20261216) were labelled again without looking at the first labels, by a separately written script (geometry re-implemented from the rule text with python-chess rays and newly attacked squares) using a fixed time per move (3 s, re-checked at 6 s) and a fresh engine per position, instead of depth 20/24. `?` when the gap is within 30 cp of 150 or the 3 s and 6 s verdicts differ. The second labels are in `second_reviewer_label`. Four disagreements in 200 positions:

- **PN-050** (first `?`, second 0): Qe7 pins the knight on e5, verified at depth 20 but not at depth 24. Adjudicated `?` (unchanged).
- **DA-016** (first 1, second 0): the second pass's 3 s search returned a one-move line, so nothing could be verified; a 6 s re-check verifies Na4 (gain 2, +2.12 against -1.64). Adjudicated 1 (unchanged).
- **MT-158** (first `?`, second 1): at 3 s the second pass does not see that the position was already lost (mate in 33 at depth 20). Adjudicated `?`.
- **MT-016** (first `?`, second 0): the second pass does not see that the position was already lost (mate in 17 at depth 24 only). Adjudicated `?`.

This is a check of how stable the labels are under a different search, not agreement between two people: both passes were made by the same AI with the same engine family.

### Error review

- **DA-126 (label 0, run 1).** ...Nxf3+ uncovers Re8 on Re4 and gives check; at depth 14 the line wins 2, at depth 20 White answers ...Qxb2 with Qg1 and the gain is 1. Depth-dependent.
- **DA-147 (label 0, rerun only).** Nd3+ is a real discovered attack, but the move played (g6) was the engine's best move at depth 20 (gap 25); at depth 14 the gap looked large. Depth-dependent.
- **DA-102 (label 1, missed in both runs).** Nxc7+ gives a discovered check from Bd5 and attacks Rb5; the rook escapes with ...Rxd5+ and is taken on d5. The detector has the candidate, but its line check (`line_benefit`, shared with forks) counts only captures on a target's starting square, so a target that moves and is taken elsewhere is not counted. A known limitation, not changed after seeing the results.
- **DA-125 (label 1, missed in run 1, found in rerun).** Ne4 (Qd8 uncovered on Nh4, the knight attacks Qd2), gain 3. Run-to-run variation at 0.5 s per move.
- **MT-169 (label 0, rerun only).** The detector reports a missed Rh5#, but the move played (Re4+) keeps a forced mate in 8 (seen at depth 14 and 20): a slower mate is not a miss. Run-to-run variation at 0.5 s per move.
- **Uncertain rows reported by the detector:** MT-016, MT-024, MT-052, MT-158 (allowed mate in 1 in positions already lost to a deep forced mate), MT-105 (missed Qb1#, but the played Be3 mates in 11), DA-055 and DA-151 (the same position, gap 143–146). PN-050 and MT-015 are uncertain and not reported.

## Task H: puzzle agreement

Run 2026-12-22 on the 1,338 held-out `eval` puzzles of `lichess-puzzles-2026-12-22-seed42` (P16.14), one run per concept: the detector is asked "does the idea exist here?" in the puzzle position and compared with the concept the puzzle was given from its Lichess themes (P16.14 mapping). Reports: `reports/puzzles-<concept>-forks-any-hanging-v1-2026-12-22.json`. Discovered attacks are measured although they are switched off.

| Concept | Eval puzzles of the concept | Agreement | Precision (95% CI) | Recall (95% CI) |
| --- | --- | --- | --- | --- |
| pin | 218 | 1125/1338 | 55% (41–68%) | 13% (9–18%) |
| skewer | 219 | 1180/1338 | 80% (71–86%) | 37% (31–44%) |
| discovered_attack | 181 | 1196/1338 | 73% (63–81%) | 34% (28–41%) |
| mate (incl. back rank) | 291 | 1311/1338 | 100% (99–100%) | 91% (87–94%) |

Agreement with machine-made tags, not accuracy. Low recall is expected for the line tactics: many Lichess pin, skewer and discovered-attack puzzles reach the idea only after a forcing first move, and the detector looks one move deep. Mates agree almost perfectly because the proof (the line replayed to checkmate) does not depend on a pattern.

## Limitations (Part 4)

- The labels were made by an AI assistant with Stockfish, not by a human, and the labels and the detectors use the same engine (deeper for the labels). Agreement may be overstated. The second pass was made by the same AI with a different method, so it is not an independent second reviewer. **To do:** a human review of every `1` and `?` and a sample of `0` labels, recorded in `notes`; first the five uncertain mate reports, which decide whether mates stay on.
- Candidate strata are over-sampled; metrics are not population-weighted. Positives are rare: pins 0, skewers 1, discovered attacks 3, so those intervals are very wide.
- Mates in 2 come only from the random stratum; all 20 labelled mates are mates in 1.
- Some Lichess games were imported by two accounts, so a few positions appear twice in a sample (pin 1 pair, skewer 2, discovered 9, mate 2; listed in `notes`). They were labelled consistently and kept, as drawn.
- These detectors run only on the player's mistakes in production; the sample includes every player turn, which is a harder test for precision (the 150 cp rule must reject the good moves).
- The engine is not fully repeatable at 0.5 s per move: the two runs differ in 4 discovered-attack rows (DA-125, DA-126, DA-147, DA-151) and 1 mate row (MT-169).

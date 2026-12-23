# Tactic taxonomy

This document defines exactly what ChessLab reports for each concept. The code in `app/analysis/` must follow these rules, and the example positions become test cases.

- Part 1: Missed knight forks (`knight_fork`), built in P8.
- Part 2: Hanging pieces (`hanging_piece`), defined in P15.01 and built in P15.02.
- Part 3: Forks by any piece (`fork`), P16.07. It replaces Part 1's `knight_fork`; Part 1's rules still apply unless Part 3 changes them.
- Part 4: Pins and skewers (`pin`, `skewer`), P16.09.
- Part 5: Discovered attacks (`discovered_attack`), P16.10.
- Part 6: Missed and allowed mates (`mate`, `back_rank_mate`), P16.11.
- Part 7: Tactics your move allowed (`kind: allowed_tactic` for `fork`, `pin`, `skewer`, `discovered_attack`), P16.12.

# Part 1: Missed knight forks (`knight_fork`)

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `knight_fork` |
| `kind` | `missed_opportunity` |
| Meaning | On one of **your** moves, a knight move was available that forked two or more worthwhile enemy targets, the engine confirms it wins something, and the move you played was clearly worse. |

Only the user's own moves are checked. The opponent's moves are never judged.

## 2. Worthwhile targets

A piece attacked by the knight **after** the knight has moved counts as a target if it is:

- the **king** (the fork gives check);
- a **rook** or **queen** (worth more than the knight, so attacking it is a threat even if it is defended);
- an **undefended** bishop or knight (no piece of its own colour defends it on the board after the knight move).

**Pawns never count.** A knight move counts as a fork **candidate** when it attacks at least **2** worthwhile targets. Geometry alone is not enough to report it; section 3 must also hold.

Material values used for counting: pawn 1, knight 3, bishop 3, rook 5, queen 9, king 0. These are counting conventions, not the engine's centipawn score.

## 3. Verified benefit

The engine evaluates the candidate move, and the first 10 plies of its best line are replayed move by move. The candidate is verified only if all of these hold:

1. **Legal:** every move of the line is legal when replayed. If not, the candidate is dropped.
2. **Benefit:** either
   - our side captures one of the forked non-king targets somewhere in the line (with any piece), **and** our net material gain over the line is **at least 2 pawns**; or
   - the engine reports a **forced mate** for our side.
3. If the line ends right after our capture and the opponent can recapture on that square, the recapture is assumed and subtracted from the gain.

## 4. "Missed"

- The candidate's score must be **at least 150 centipawns better** than the score of the move actually played.
- Both scores come from the **same point of view** (the side to move) and the **same engine limits** (same depth, time and hash).
- If the move played **is** the fork, nothing is missed and nothing is reported.
- At most **3** candidates are verified per position, the most valuable target sets first. If several verify, the one with the largest gap is reported.

## 5. Dedupe across consecutive turns

The same fork can stay available for several of your turns (same knight move, same target squares). That is **one** missed idea, so it produces **one** finding, at the first ply where it was missed.

A turn without a verified fork resets this. If the same fork appears again later, it counts as a new finding.

## 6. Out of scope (not reported by `forks-v1`)

- **Allowed forks:** "your move let the opponent fork you". This is a different finding, which may come later. It must never be merged with missed forks in statistics.
- **Forks by other pieces:** bishop, rook, queen, pawn or king forks, and double attacks by discovered attack.
- Forks whose only targets are pawns, or defended minor pieces.
- Benefits that appear only after the 10-ply verification line.
- Hanging pieces, sacrifices and other tactics, which are separate concepts.

## 7. Example positions

Checked with the manual's `forks.py` and `verify.py` logic against Stockfish 15.1 at depth 16 (the engine in the API image). cp = centipawns, from the side to move's point of view.

### Positive (must be reported)

| # | FEN | Fork | Targets | Engine line | Gain | Candidate vs played |
|---|---|---|---|---|---|---|
| P1 | `r3k3/5p1p/6p1/1N6/8/6P1/5PKP/8 w - - 0 1` | Nc7+ | Ke8, Ra8 | Nc7+ Kd7 Nxa8 | +5 | +487 vs Kf3 −292 (gap 779) |
| P2 | `6k1/pp1q3p/8/8/4N3/8/PP3PPP/3Q2K1 w - - 0 1` | Nf6+ | Kg8, Qd7 | Nf6+ Kg7 Qxd7+ Kxf6 | +8 | +3483 vs h3 −564 |
| P3 | `3q2k1/5ppp/8/8/6n1/8/6PP/3Q3K b - - 0 1` | ...Nf2+ | Kh1, Qd1 | ...Nf2+ Kg1 Nxd1 | forced mate | mate in 9 vs ...h6 −455 |
| P4 | `4k3/5ppp/8/1b6/4N3/8/5PPP/6K1 w - - 0 1` | Nd6+ | Ke8, undefended Bb5 | Nd6+ Kd7 Nxb5 | +3 | +458 vs h3 0 (gap 458) |
| P5 | `2q3k1/pp3ppp/8/3N4/8/7P/PP3PP1/3R2K1 w - - 0 1` | Ne7+ | Kg8, Qc8 | Ne7+ Kf8 Nxc8 | +10 | +838 vs Kh2 −236 (gap 1074) |
| P6 | `3r2k1/5ppp/8/8/1n6/8/5PPP/R3KB2 b - - 0 1` | ...Nc2+ | Ke1, Ra1 | ...Nc2+ Ke2 Nxa1 | +5 | +560 vs ...h6 0 (gap 560) |

P2 shows that the capture does not have to be made by the knight. P3 and P6 check the rules from Black's side.

### Negative (must not be reported)

| # | FEN | Why not |
|---|---|---|
| N1 | `4k3/8/8/1p1p4/8/2N5/8/4K3 w - - 0 1` | The knight on c3 attacks two pawns. Pawns are never targets, so there is no candidate. |
| N2 | `4k3/2p1p3/1b3b2/8/4N3/8/8/4K3 w - - 0 1` | Nd5 hits Bb6 and Bf6, but both are defended by pawns. Defended minor pieces are not targets, so there is no candidate. |
| N3 | `6k1/3q2p1/8/8/4N3/8/8/6K1 w - - 0 1` | Nf6+ forks Kg8 and Qd7 on paper, but ...gxf6 simply takes the knight. There is no capture of a target and the gain is −3, so verification fails. |
| N4 | `r3r2k/8/8/1N6/8/8/5PPP/6K1 w - - 0 1` | Nc7 forks both rooks, but ...Ra1 is mate (back rank). Verification fails. |
| N5 | `6k1/5ppp/8/q3r3/8/7P/3N1PP1/3Q2K1 w - - 0 1` | Nc4 forks Qa5 and Re5, but ...Re1+ Kh2 Rxd1 Nxa5 is an even trade (gain 0, below 2). Verification fails. |
| N6 | `r3k3/5p1p/6p1/1N6/8/6P1/5PKP/8 w - - 0 1`, move played: **Nc7+** | Same position as P1, but the player found the fork. Nothing was missed. |

Out-of-scope example: `r5k1/6pp/8/8/8/1B6/5PPP/6K1 w - - 0 1`, where Bd5+ forks Kg8 and Ra8. It is a real fork, but by a bishop, so it is not reported. Note: the Stockfish 15.1 build in the API image crashes (segmentation fault) when searching this position to depth 16.

## 8. Hand review (P8.12, `forks-v1`)

Reviewed on 2026-12-02. The 10 findings came from local Compose runs over 675 imported games: 275 mostly DrNykterstein games, 200 `maia1` games and 200 `maia5` games (Lichess's human-like Maia bots). Each finding was re-checked with Stockfish 15.1 at depth 22 (the pipeline uses depth 14), comparing the fork with the move actually played. Scores are in pawns, from the moving side's point of view.

| # | Game, ply | FEN before | Played | Fork, targets | Depth 22: played vs fork | Verdict |
|---|---|---|---|---|---|---|
| 1 | [2WzTqTeg](https://lichess.org/2WzTqTeg), 36 | `r1b1r1k1/5p1p/p5p1/3Np2n/7q/3BQ3/PPP2PPP/3RR1K1 w - - 2 19` | Nb6 | Nc7: Ra8, Re8 | +2.54 vs +4.26 | Correct: wins the exchange (Nxa8). |
| 2 | [WjOZJ4sD](https://lichess.org/WjOZJ4sD), 67 | `7r/p4n2/1p2kPp1/2p1n1P1/P3P3/2P5/1PKR4/6R1 b - - 6 34` | ...Rh5 | ...Nf3: Rd2, Rg1 | +1.93 vs +4.70 | Correct: wins the exchange (...Nxg1). |
| 3 | [Jc5BJwDG](https://lichess.org/Jc5BJwDG), 152 | `7Q/8/5K2/5N2/8/8/2q3k1/8 w - - 3 77` | Qg7+ | Ne3+: Kg2, Qc2 | +0.07 vs mate in 12 | Correct: wins the queen. |
| 4 | [Jc5BJwDG](https://lichess.org/Jc5BJwDG), 154 | `8/6Q1/5K2/5N2/8/8/2q5/5k2 w - - 5 78` | Qg6 | Ne3+: Kf1, Qc2 | 0.00 vs mate in 10 | Correct: wins the queen. |
| 5 | [Jc5BJwDG](https://lichess.org/Jc5BJwDG), 156 | `8/8/5KQ1/5N2/8/8/6q1/5k2 w - - 7 79` | Kg7 | Ne3+: Kf1, Qg2 | −0.31 vs mate in 11 | Correct: wins the queen. |
| 6 | [ln8lcvaA](https://lichess.org/ln8lcvaA), 50 | `4r1k1/4pp1p/2p3p1/p1P5/r3Nb2/7P/2P2P2/3RR1K1 w - - 0 26` | Nc3 | Nf6+: Kg8, Re8 | −4.53 vs −0.13 | Correct: wins the exchange back; a losing position becomes equal. |
| 7 | [ln8lcvaA](https://lichess.org/ln8lcvaA), 54 | `4r1k1/4pp1p/2p3pb/p1P5/2r1N3/7P/2P2P2/3RR1K1 w - - 4 28` | c3 | Nd6: Rc4, Re8 | −4.62 vs +3.52 | Correct: wins a rook. |
| 8 | [zBDM2hvF](https://lichess.org/zBDM2hvF), 31 | `r4r2/ppp1ppk1/4b1p1/6Pn/3RP3/2N5/PPP5/2K2BNR b - - 0 16` | ...Rad8 | ...Ng3: Rh1, undefended Bf1 | −3.74 vs 0.00 | Correct: wins the exchange; a losing position becomes equal. |
| 9 | [0b427FI1](https://lichess.org/0b427FI1), 20 | `r2qk2r/pb1nbppp/1pp1p3/3n2B1/3PN3/3B1N2/PPP1QPPP/2KR3R w kq - 6 11` | Bxe7 | Nd6+: Ke8, undefended Bb7 | +0.57 vs +2.49 | Correct: wins the bishop on b7. |
| 10 | [dTif4lPB](https://lichess.org/dTif4lPB), 19 | `r1b1k1nr/pp3ppp/4p3/3pP3/1q1n4/1P3N2/P2Q1PPP/RN2KB1R b KQkq - 1 10` | ...Nxf3+ | ...Nc2+: Ke1, Ra1 | +2.05 vs +4.39 | Correct: wins the exchange (...Nxa1). |

Result: 10 of 10 correct, no false positives, so no rule or threshold change and `PIPELINE_VERSION` stays `forks-v1`.

Decisions:
- Findings 3 to 5 are the same idea (Ne3+ forking king and queen) missed on three turns in a row. Because the king or queen stood on a different square each time, the dedupe rule in section 5 keeps them as three findings. We keep that: each turn was a separate chance, and a separate mistake.
- Findings 6 and 8 do not win the game; they turn a lost position into an equal one. They still count, because the rule is "clearly better than the move played", not "winning".

Observed rate: missed knight forks are rare. 2 findings per 200 `maia5` games, 3 per 200 `maia1` games, and 5 in the 275 mostly DrNykterstein games. Most games will show no finding, which is expected.

# Part 2: Hanging pieces (`hanging_piece`)

This part defines what ChessLab reports as leaving a piece hanging. The detector in `app/analysis/hanging.py` (P15.02) must follow these rules, and the examples in section 7 become its test cases.

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `hanging_piece` |
| `kind` | `left_piece_capturable` |
| Meaning | One of **your** moves let the opponent win material by capturing one of your pieces, the engine confirms the loss, and a clearly better move was available. |

Only the user's own moves are checked. Any piece can be the victim (pawn to queen) and any enemy piece can make the capture. The hanging piece does not have to be the piece that moved: moving a defender away counts too (example H5).

## 2. Two evidence types, never mixed

- `left_piece_capturable`: your move let the opponent win material by a capture. **Built in P15.02.**
- `missed_profitable_capture`: the opponent's piece was hanging and you did not take it. **Defined here, not built yet.** It uses the mirror of the rules below: you could have captured, the capture keeps at least 2 pawns of material over the line, and it is at least 200 centipawns better than the move you played.

They answer different questions ("what did you give away" and "what did you miss"), so they are stored, counted and reported separately, never summed.

## 3. The rules

A move is reported only if **all** of these hold. Scores come from the same engine with the same limits, from the moving side's point of view.

1. **Clearly worse:** the best move scores at least **200 centipawns** more than the move played. A sacrifice the engine approves of fails this rule, so it is never called a mistake (example N2).
2. **The punishment is a capture:** the first reply in the engine's line after the move played captures one of your pieces. If the punishment is a fork, a mate threat or a pin, the finding belongs to another concept (example N4).
3. **The piece was hanging:** on the board after your move, the captured piece is **undefended** (none of your pieces attacks its square), **or** the capturing piece is **cheaper** than it (for example a pawn takes a knight). A defended piece taken by an equal or more valuable piece is a trade, not a hanging piece (examples N1 and N3).
4. **The loss is real:** the first **6 plies** of the engine line, starting with your move, are replayed, and your side ends at least **2 pawns** of material down. This filters out pieces you win back at once. Losing only a pawn is below the threshold (example N5).
5. **Legal:** every move of the line must be legal when replayed; otherwise nothing is reported.

Material values are the same as Part 1: pawn 1, knight 3, bishop 3, rook 5, queen 9, king 0. The constants live in `hanging.py`: `BLUNDER_THRESHOLD_CP = 200`, `LINE_PLIES = 6`, `MIN_LOSS = 2`.

If the move played is the best move, the gap is 0 and nothing is reported (example N6).

## 4. Cost: only cheap candidates reach the engine

Checking every move with the engine would make analysis far slower on the free server (ADR 0004). A move is sent to the engine only if, after it, the opponent has a legal capture of one of your pieces worth at least 2 pawns (so never a lone pawn) that is undefended or attacked by a cheaper piece (`hanging_candidate()` in `hanging.py`). Every other move is skipped without an engine call. Each candidate costs two engine calls: one for the move played and one for the best move.

Measured on 2026-12-10 over the 716 imported Lichess games in the local database (24,531 of the player's moves): 9.2% of moves pass this filter, against 4.4% for the knight-fork filter. 8.4% pass only the hanging filter, which is about 5.8 extra engine calls per game. See OPERATIONS.md.

## 5. Out of scope (not reported as `hanging_piece`)

- A punishment that is not a capture: forks, pins, skewers, mate threats. These are separate concepts (P16).
- Losses that appear only after the 6-ply line.
- Even trades, and captures that are immediately won back.
- Strategic losses (bad structure, weak king) with no capture.
- Losing a single pawn (below the 2-pawn threshold).

## 6. Known limitation

The rule looks only at the engine's **first** capture. Sometimes the best capture is made by a more valuable piece on a square that looks defended, because recapturing would lose even more. Example: `r2qk3/pp3ppp/4p3/8/8/2N5/PP3PPP/R2Q2K1 w - - 0 1`, move played Nd5. The engine replies ...Qxd5 (gap 561, White loses 3): recapturing with Qxd5 only trades queens after ...exd5, so White stays a knight down. Rule 3 rejects it, since the knight is defended and the queen is not cheaper, so the detector misses this real mistake. We accept this miss to keep false positives low; the P15.06 evaluation measures how often it happens.

## 7. Example positions

Checked against Stockfish 15.1 at depth 16 (the engine in the API image) with the rules above. Gap = best move score minus played move score, in centipawns. Loss = material your side loses over the first 6 plies of the engine line.

### Positive (must be reported)

| # | FEN | Move played | Engine line | Hanging piece | Gap | Loss |
|---|---|---|---|---|---|---|
| H1 | `r2qk3/pp3ppp/4p3/8/8/8/PP3PPP/R2Q2K1 w - - 0 1` | Qd5 | Qd5 Qxd5 h4 Rd8 g4 Qd1+ | Queen, undefended | 579 | 9 |
| H2 | `r3k3/ppq2ppp/4p3/8/8/2N5/PP3PPP/R2Q2K1 w - - 0 1` | Nd5 | Nd5 exd5 Qd3 Rd8 Qxh7 Qe5 | Knight, taken by a cheaper pawn | 427 | 2 |
| H3 | `3rk3/pp3ppp/8/8/8/8/PB3PPP/2R3K1 w - - 0 1` | Bd4 | Bd4 Rxd4 g3 Kd7 Rc3 a5 | Bishop, undefended | 747 | 3 |
| H4 | `3r2k1/5ppp/8/8/8/2N5/5PPP/6K1 b - - 0 1` | ...Rd5 | ...Rd5 Nxd5 Kf8 f4 Ke8 Kf2 | Rook, undefended and taken by a cheaper knight | 1131 | 5 |
| H5 | `r3k3/pp3ppp/1b6/8/3N4/8/PP3PPP/3R2K1 w - - 0 1` | Rc1 | Rc1 Bxd4 g3 Rd8 Rc7 b5 | Knight on d4: the rook stopped defending it | 478 | 3 |
| H6 | `4k3/pp1q1ppp/8/8/8/5P2/PP1Q1P1P/6K1 b - - 0 1` | ...Qg4+ | ...Qg4+ fxg4 Ke7 Qd5 b5 Kg2 | Queen, taken by a pawn (giving check does not save it) | 987 | 9 |

H4 and H6 check the rules from Black's side. H5 shows that the hanging piece does not have to be the piece that moved.

### Negative (must not be reported)

| # | FEN | Move played | Result | Why not |
|---|---|---|---|---|
| N1 | `r4rk1/pp3ppp/8/4q3/8/2P5/PP1Q1PPP/R4RK1 w - - 0 1` | Qd4 | Qd4 Qxd4 cxd4: gap 92, loss 0 | An even queen trade: the queen is defended by c3 and the capturing queen is not cheaper. |
| N2 | `1r4k1/5ppp/8/8/8/8/3Q1PPP/3R2K1 w - - 0 1` | Qd8+ | Qd8+ Rxd8 Rxd8#: gap 0, loss 4 | A sound sacrifice: the queen is taken by a cheaper rook, but it is the best move (mate), so rule 1 fails. |
| N3 | `1q2k3/ppp2ppp/8/8/3P4/5N2/PPP2PPP/3Q2K1 w - - 0 1` | Ne5 | Ne5 Qd8 Qg4 c5: gap 23 | The knight is attacked only by the queen and defended by d4; the engine does not take it. |
| N4 | `6k1/6pp/8/8/1n6/8/5KPP/R7 w - - 0 1` | Ke3 | Ke3 Nc2+ Kd3 Nxa1: gap 786, loss 5 | A real blunder, but the punishment is a knight fork, not a capture. It belongs to "allowed forks" (P16.12). |
| N5 | `4k3/pp3ppp/8/8/3n4/8/1P3PPP/5RK1 w - - 0 1` | b3 | b3 Nxb3 Rd1 Ke7: gap 306, loss 1 | Only a pawn is lost, below the 2-pawn threshold. |
| N6 | `3rk3/pp3ppp/8/8/8/8/PB3PPP/2R3K1 w - - 0 1` | Bxg7 | Bxg7 Rd6 a4 Ra6: gap 1 | Same position as H3, but the player chose the best move. Nothing was given away. |

# Part 3: Forks by any piece (`fork`, P16.07)

Part 1 described knight forks only. From P16.07 one concept, `fork`, covers a fork by **any** piece. Everything in Part 1 still holds (verified benefit, "missed", dedupe, explanations from evidence only) except the changes below.

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `fork` (stored as `knight_fork` before P16.07; the migration `d0a20607c84b` renames every finding, puzzle, session and rating, so each player keeps their knight-fork rating as their fork rating) |
| `kind` | `missed_opportunity` |
| Forking piece | pawn, knight, bishop, rook, queen or king. It is not stored separately: the evidence already holds `fen_before` and `candidate_uci`, which give the piece, and the explanation names it ("the queen move Qe2+ …"). |

## 2. Worthwhile targets, by forking piece

A piece attacked by the forking piece **after** it has moved counts as a target if it is:

- the **king** (the fork gives check), unless the forking piece is our king;
- worth **more** than the forking piece (pawn 1, knight 3, bishop 3, rook 5, queen 9), even if defended;
- or **undefended** (then even an equal or smaller piece is simply lost).

Pawns never count. Special cases:

- **King forks:** a king can only take an undefended piece, so both targets must be undefended.
- **Queen forks:** a queen is worth more than any target, so a target that can take it wins. The candidate is dropped if any enemy piece other than the king attacks the queen's new square (it takes the queen, or trades it off for its own queen), or the enemy king attacks it and nothing defends it.
- **Promotion:** the forking piece is the piece after promotion.

As before, at least **2** targets make a candidate, and the engine must still verify the benefit (Part 1, section 3). That check is what rejects geometric forks that lead nowhere: a fork that only wins a piece into a drawn ending, or one the opponent answers with a stronger counter-attack.

## 3. Budget

More candidates per position: every piece type can now fork. The cap stays the same (`MAX_CANDIDATES_PER_POSITION` = 3, the most valuable target sets first), so the number of engine calls per position does not grow.

## 4. Example positions (unit tests in `tests/test_forks.py`)

| Piece | FEN (White to move) | Fork | Result |
|---|---|---|---|
| queen | `4k3/8/8/7r/8/8/8/3QK3 w - - 0 1` | Qe2+ | candidate; with Stockfish depth 14: verified, wins the rook (+6.79) |
| bishop | `4k3/8/8/8/r7/8/1P5P/4KB2 w - - 0 1` | Bb5+ | candidate; verified, wins the rook (+10.48) |
| rook | `4k3/8/8/R6b/8/8/8/6K1 w - - 0 1` | Re5+ | candidate; verified, wins the bishop (+5.13) |
| pawn | `4k3/8/8/2n1b3/8/3P4/8/4K3 w - - 0 1` | d4 | candidate (geometry test) |
| king | `4k3/8/8/8/2n1n3/8/3K4/8 w - - 0 1` | Kd3 | candidate (geometry test) |
| queen, negative | `4k3/8/8/r7/8/8/8/3QK3 w - - 0 1` | Qa4+ | not a candidate: ...Rxa4 |
| queen, negative | `4k3/4q3/8/7r/8/8/8/3QK3 w - - 0 1` | Qe2 | not a candidate: ...Qxe2+ Kxe2 |
| king, negative | `8/8/8/4k3/2n1n3/8/3K4/8 w - - 0 1` | Kd3 | not a candidate: the black king defends e4 |
| bishop, negative (engine) | `4k3/8/8/8/r7/8/8/4KB2 w - - 0 1` | Bb5+ | candidate, but not verified: bishop against bare king is a draw, so the gap is below 150 cp |

The engine results were checked once with Stockfish 15.1 at depth 14 in the API image on 2026-12-14. P16.08 measures precision and recall on real games, per forking piece.


# Part 4: Pins and skewers (`pin`, `skewer`, P16.09)

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `pin` or `skewer` |
| `kind` | `missed_opportunity` (P16.12 adds `allowed_tactic`) |
| Meaning | On one of **your** moves, a bishop, rook or queen move was available that lined up two enemy pieces, the engine confirms it wins material, and the move you played was clearly worse. |
| `targets` | two entries with `role`: `front` (the first enemy piece on the line) and `back` (the one behind it) |

Pins and skewers are found only by the mistake check (P16.05): on your mistakes and blunders, not in the whole-game scan. That keeps the engine budget of the scan unchanged.

## 2. Geometry (the candidate)

After our bishop, rook or queen moves, walk each line it moves along (bishops diagonals, rooks ranks and files, queens both) from its new square. The first piece met is the **front** piece, the next piece on the same line after empty squares only is the **back** piece. Both must be enemy pieces, and neither may be a pawn.

- **Pin:** the back piece is worth more than the front piece (pawn 1, knight 3, bishop 3, rook 5, queen 9, king above all). With the king behind it is an absolute pin. The piece to win is the **front** piece.
- **Skewer:** the front piece is worth more than the back piece (usually the king or the queen in front). The front piece has to move, and the piece to win is the **back** piece.
- Pieces of equal value (a rook in front of a rook) are neither.
- A move that is itself checkmate is not a pin or skewer: it belongs to the mate concept (Part 6), even if it also lines pieces up.
- Promotions are not considered.

## 3. Verified benefit and "missed"

Exactly as for forks (Part 1, sections 3 and 4): the engine line after the candidate (10 plies) must be legal and capture **the piece to win** with a net gain of at least 2 pawns, or force mate; and the candidate must score at least 150 centipawns more than the move played. At most `MAX_CANDIDATES_PER_POSITION` (3) candidates of each kind are checked per position, the most valuable piece to win first.

The code reuses `verify_fork` unchanged: it works for any candidate that has a move and the targets its line must capture.

## 4. Explanations

From the stored evidence only (`explain_line_tactic` in `app/explain/templates.py`):

- pin: "On move 12 (White), the bishop move Bb5 was available. It pins the knight on c6 to the king on e8: the knight cannot move without exposing it. After the strongest reply found, … it wins about 3 pawns of material. You played … instead."
- skewer: "… the rook move Ra5+ was available. It attacks the king on d5, and when the king moves, the rook on h5 behind it is exposed. …"

## 5. Example positions

Positions marked *test* are unit tests in `tests/test_pins.py` (geometry, plus the verified pin with a fake engine). Positions marked *real* come from imported Lichess games, found with `evaluation/find_examples.py` and checked with Stockfish 15.1 at depth 14 / 0.5 s in the API image on 2026-12-14 ("gap" is the candidate's score minus the score of the move played).

### Positive (must be reported)

| Kind | FEN | Candidate | Source and result |
|---|---|---|---|
| pin (absolute) | `4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1` | Bb5 | *test*: the knight on c6 is pinned to the king |
| pin (relative) | `3qk3/8/8/3n4/8/8/8/R3K3 w - - 0 1` | Rd1 | *test*: the knight on d5 is pinned to the queen |
| skewer (rook) | `8/8/8/3k3r/8/8/8/R3K3 w - - 0 1` | Ra5+ | *test*: the king moves, Rxh5 |
| skewer (bishop) | `8/8/8/B1k5/7K/8/8/6r1 w - - 0 1` | Bb6+ | *test*: the king moves, Bxg1 |
| pin | `8/5k2/R4p2/pBPr1p1p/P6P/5P2/2b3P1/6K1 w - - 4 34` | Bc4 | *real*: pins the rook on d5 to the king on f7; gap +2.52, wins the exchange (played: c6) |
| pin | `3r2k1/p4pp1/8/8/1Qb1Pq2/P4P2/2BR4/2K5 b - - 6 40` | Qe3 | *real*: pins the rook on d2 to the king on c1; gap +3.79 (played: Rxd2, an even trade) |
| skewer | `1r4k1/4brpp/3q1p1B/p1pp4/1p2P1Q1/6R1/PPP2PPP/R5K1 w - - 2 21` | Bf4 | *real*: attacks the queen on d6, the rook on b8 behind it falls; gap +4.83 (played: exd5) |
| skewer | `r4rk1/ppp2ppp/8/3p4/3q1P2/P1P5/2Kn3P/1R6 b - - 2 24` | Qe4+ | *real*: check, then Qxb1; gap +5.47 (played: Nxb1, also winning but less) |

### Negative (must not be reported)

| Kind | FEN | Candidate | Why not |
|---|---|---|---|
| neither | `8/8/8/3r3r/8/8/8/R3K1k1 w - - 0 1` | Ra5 | *test*: equal pieces are neither a pin nor a skewer |
| neither | `4k3/8/2p5/8/8/8/8/4KB2 w - - 0 1` | Bb5 | *test*: pawns never count |
| neither | `4k3/8/2N5/8/8/8/8/4KB2 w - - 0 1` | Bb5 | *test*: the line stops at the first piece, ours included |
| neither | `4rrk1/R6p/3p2pb/1p3q2/2p5/2P2P2/1P3Q1P/3K1B1R b - - 1 27` | Qb1# | *test (real position)*: checkmate belongs to Part 6; Re1+ (pin) and Qxf3+ (skewer) are still candidates |
| skewer | `r2q1rk1/p2nppbp/3p2p1/3Q4/2N5/6PP/PP2PP2/R1B2RK1 w - - 1 15` | Qxa8 | *real*: lines up the queen on d8 and the rook on f8, but ...Qxa8 takes the queen (score -4.87) |
| skewer | `2rq1rk1/p4pbp/4pnp1/3p4/1P6/P2QB1PP/4PP2/2R2RK1 w - - 1 21` | Rxc8 | *real*: ...Qxc8 is an even trade; no material won |
| pin | `r1b1k1nr/pppp1ppp/8/2b1q3/4P3/2P2N2/PP3PPP/R1BQKB1R b KQkq - 2 8` | Qh5 | *real*: pins the knight on f3 to the queen, but the move played (Qxe4+) was better |
| pin | `r1b1k2r/pppp1ppp/5n2/2b5/4q3/2P2N2/PP2BPPP/R1BQ1RK1 b kq - 3 10` | Qd3 | *real*: ...Bxd3 takes the queen |

P16.13 measures precision and recall on real games for both concepts.

# Part 5: Discovered attacks (`discovered_attack`, P16.10)

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `discovered_attack` |
| `kind` | `missed_opportunity` (P16.12 adds `allowed_tactic`) |
| Meaning | On one of **your** mistakes, moving one piece out of the way of your bishop, rook or queen would have made two threats at once, the engine confirms it wins material, and the move you played was clearly worse. |
| `targets` | `discovered` (what the line piece now attacks), then `second` (what the moving piece attacks from its new square) and `captured` (what the moving piece took), when present |

Like pins and skewers, discovered attacks are found only by the mistake check (P16.05), not in the whole-game scan.

## 2. Geometry (the candidate)

One of our pieces (the **moving piece**, any type) stands on a line between our bishop, rook or queen (the **line piece**) and an enemy piece (the **target**), with nothing else between them. The line must be one the line piece moves along (a bishop sees diagonals, a rook ranks and files, a queen both).

1. **Uncovered:** the moving piece leaves the line, so after the move the line piece attacks the target. A move along the same line uncovers nothing, and a move that captures the target itself is a plain capture, not a discovered attack.
2. **Discovered threat:** the target is the king (discovered check), a piece worth more than the line piece, or an undefended piece. Never a pawn.
3. **Second threat, from the moving piece:** it captures a piece (not a pawn), or from its new square it attacks a worthwhile target as defined for forks (Part 3), the king included (check). Without a second threat it is not a candidate: a single new attack can usually be met. A double check on the king that is already the discovered target is not a second threat on its own, because nothing else is attacked.
4. A move that is itself checkmate is not a discovered attack: it belongs to the mate concept (Part 6).
5. A move that opens two lines at once is one candidate (its most valuable version).

## 3. Verified benefit and "missed"

As for forks (Part 1, sections 3 and 4): the engine line (10 plies) must be legal and capture one of the `targets` (not the king) with a net gain of at least 2 pawns, or force mate, and the candidate must score at least 150 centipawns more than the move played. At most 3 candidates per position are checked, the most valuable targets first.

## 4. Explanation

"On move 14 (Black), the bishop move Bxh2+ was available. It moves the bishop out of the way of your queen on d8, which now attacks the queen on d3, while the bishop itself attacks the king on g1. Two threats at once: the opponent can only answer one. After the strongest reply found, … it wins about 5 pawns of material. You played Bb7 instead."

## 5. Example positions

*test*: unit tests in `tests/test_discovered.py`. *real*: imported Lichess games, found with `evaluation/find_examples.py discovered_attack` and checked with Stockfish 15.1 at depth 14 / 0.5 s in the API image on 2026-12-14.

### Positive (must be reported)

| FEN | Candidate | Source and result |
|---|---|---|
| `3q2k1/5ppp/8/3N4/8/8/5PPP/3R2K1 w - - 0 1` | Nf6+ (or Ne7+) | *test*: check by the knight, Rd1 now attacks Qd8 |
| `4k3/8/8/2q5/4N3/8/8/4R1K1 w - - 0 1` | Nxc5+ | *test*: discovered check while the knight takes the queen |
| `r1bq1rk1/2p2ppp/p2b1n2/1p6/1P6/P1NQPN2/3B1PPP/R4RK1 b - - 0 14` | Bxh2+ | *real*: Qd8 now attacks Qd3, the bishop gives check; gap +4.59, wins 5 (played: Bb7) |
| `3r2k1/Bp3ppp/8/5b2/8/1P5P/P2n1PP1/3R2K1 b - - 2 23` | Nf3+ | *real*: Rd8 now attacks Rd1, the knight gives check; gap +2.94, wins 3 (played: Bc2) |
| `8/p1k5/1bp5/r2pNK2/8/1B1P2B1/P7/8 w - - 8 48` | Nc4+ | *real*: discovered check from Bg3, the knight attacks Ra5; gap +3.26, wins 2 (played: Bh4) |
| `r1bq1rk1/1p3pbp/p2p1np1/3Pp3/2B4N/4B3/PPPQ1PPP/2KR3R b - - 1 13` | Ne4 | *real*: Qd8 now attacks Nh4, the knight attacks Qd2; gap +1.65, wins 3 (played: b5) |

### Negative (must not be reported)

| FEN | Candidate | Why not |
|---|---|---|
| `4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1` | any knight move | *test*: discovered check, but nothing else is attacked (Nd6+ and Nf6+ double-check the same king) |
| `4k3/8/8/4p3/4N3/8/8/4R1K1 w - - 0 1` | any knight move | *test*: the uncovered piece is a pawn |
| `3k4/8/8/8/3R3n/8/8/3QK3 w - - 0 1` | Rd5, Rd6, Rd2 … | *test*: the rook stays on the d-file, so nothing is uncovered (the moves along rank 4 are candidates) |
| `R2N3k/6pp/8/8/8/8/8/6K1 w - - 0 1` | Nf7# | *test*: checkmate belongs to Part 6 |
| `6k1/5p1p/3pp1p1/8/1pb5/8/4qPPP/Q4RK1 b - - 2 34` | Qxf1+ | *real*: the queen takes the uncovered rook itself: a capture, not a discovered attack |
| `r1b2r2/p3qpk1/2pN2pp/4p3/2Pp4/Q2P2P1/4PP1P/RR4K1 w - - 0 20` | Nxc8 | *real*: Qa3 now attacks Qe7, but the engine finds no gain over the move played (Nf5+) |
| `rnbqr1k1/ppp3pp/5p2/8/3P1B2/PQP1nN2/4B1PP/R4RK1 b - - 3 15` | Nd5 | *real*: Re8 now attacks Be2 and the knight attacks Bf4, but nothing is won (played: Kh8) |

P16.13 measures precision and recall on real games.

# Part 6: Missed and allowed mates (`mate`, `back_rank_mate`, P16.11)

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `back_rank_mate` when the final position is a back-rank mate (section 3), otherwise `mate` |
| `kind` | `missed_opportunity`: you had a forced mate in 1 or 2 and did not play it. `allowed_tactic`: your move let the opponent mate in 1 or 2. One move can be both, so `kind` is part of the evidence key (`uq_evidence_ply` = run, ply, concept, kind). |
| `candidate` | missed: the first mating move. allowed: the engine's best move, the one that avoided it. |
| `line` | missed: the mating line. allowed: your move, then the opponent's mating line. Both start from the position before your move and end in checkmate. |
| `targets` | one entry: the mated king, `role: mated` |

## 2. The rules

No candidate geometry: the proof is the engine line itself, replayed move by move on the board.

- **Missed:** the engine's best line in the position before your move is a forced mate in 1 or 2 (`MAX_MATE = 2`) for you; you played another move; the move you played does not itself keep a forced mate (a slower mate is not a miss); and the line, replayed, is legal and ends in checkmate.
- **Allowed:** after your move the engine finds a forced mate in 1 or 2 for the opponent, the line (your move, then theirs) replays to checkmate, and the position before your move was not already lost to a forced mate (then every move gets mated and your move did not allow it).
- Mates in 3 or more are not reported: the scores still show them on the graph, but the explanation would be too long to check.
- **Which moves are checked:** the mistake check (P16.05) on the player's moves. A move where the browser's scores show a missed or allowed mate in 1 or 2 is checked even if it is only an inaccuracy (Lichess's rules make a lost mate at least an inaccuracy), and before blunders. The server's engine then confirms it: the browser's scores only choose which moves to check.
- Mate comes first in `DETECTORS`, so a move that both misses a mate and a fork is named by the mate.
- A move that gives checkmate is never reported as a pin, skewer, discovered attack or fork candidate (Parts 4 and 5): it is a mate.

## 3. Back-rank mate

The final position is a back-rank mate when all of these hold:

1. the mated king stands on its own first rank (rank 1 for White, rank 8 for Black);
2. every piece giving check is a rook or a queen standing on that same rank;
3. on the rank in front of the king, the squares next to and in front of it are each either occupied by the king's own pieces (at least one of them) or attacked by the opponent.

So Ra8# against a king on g8 behind its own f7, g7 and h7 pawns is a back-rank mate; Rh8# against a bare king on a8 with the other king covering a7 and b7 is a plain `mate`.

## 4. Explanations

- missed: "On move 3 (White), you had a forced checkmate in 1 move: Qh5#. You played Nc3 instead. (Line found at search depth 14 and replayed to checkmate on the board.)"
- allowed: "On move 20 (White), your move Rd7 allowed checkmate in 2 moves: Ra1+ Rd1 Rxd1#. A different move would have avoided it. It is a back-rank mate: your king is shut in by its own pieces on the rank in front of it. (…)"

## 5. Example positions

*test*: unit tests in `tests/test_mates.py` (scripted engine). *real*: imported Lichess games, found with `evaluation/find_examples.py mate` (it pre-filters with python-chess for mates in 1) and checked with Stockfish 15.1 at depth 14 / 0.5 s in the API image on 2026-12-14.

### Positive (must be reported)

| FEN | Move played | Finding | Source |
|---|---|---|---|
| `6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1` | h3 | missed `back_rank_mate`: Ra8# | *test* |
| `k7/8/1K6/8/8/8/8/7R w - - 0 1` | Rh2 | missed `mate` (not back rank: no own pieces shut the king in): Rh8# | *test* |
| `k7/8/2K5/8/8/8/8/7R w - - 0 1` | Rh2 | missed `mate` in 2: Kb6 Kb8 Rh8# | *test* |
| `r5k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1` | Rd7 | allowed `back_rank_mate` in 2: Ra1+ Rd1 Rxd1# (h3 was safe) | *test* |
| `4rrk1/R6p/3p2pb/1p3q2/2p5/2P2P2/1P3Q1P/3K1B1R b - - 1 27` | Be3 | missed `mate`: Qb1# | *real* |
| `6k1/1R3ppp/3N4/r3p3/P7/6PK/2n2r1P/R7 b - - 0 29` | Nxa1 | allowed `back_rank_mate`: Rb8# | *real* |
| `3r2k1/ppp2ppp/8/8/6b1/2NB2B1/PP3KP1/4R3 b - - 3 21` | Rxd3 | allowed `back_rank_mate`: Re8# | *real* |
| `r1b2rk1/ppp2ppp/3p4/6N1/4Q1B1/1PP5/P4PPP/R1B3K1 b - - 1 17` | Bxg4 | allowed `mate`: Qxh7# | *real* |
| `2kr4/ppp2Rpp/4p3/1P2q3/8/7P/6P1/2Q3K1 b - - 7 30` | Qxb5 | allowed `mate`: Qxc7# | *real* |

### Negative (must not be reported)

| FEN | Move played | Why not |
|---|---|---|
| `k7/8/2K5/8/8/8/8/7R w - - 0 1` | Rh7 | *test*: the move played still mates by force (in 3): a slower mate is not a miss |
| `k7/8/2K5/8/8/8/8/7R w - - 0 1` | Rh2 | *test*, with a corrupted engine line (Kb6 Kb8 Rh7) that does not end in mate: nothing is stored |
| `r5k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1` | Rd7 | *test*, with every move scored as mated: the position was already lost, the move did not allow it |
| `6k1/5p2/3pp3/pp4P1/2B1PK2/r5P1/2P4n/3R4 b - - 0 37` | Rf3# | *real*: the player found the mate |
| `4r1kq/1p2R3/p3Q1p1/1b1p2N1/8/4P3/P5KP/1R6 b - - 2 29` | Kf8 | *real*: every move gets mated (the engine's best is also mated in 1) |

The engine is not perfectly repeatable at 0.5 s per move: one real position (`8/p6p/7P/1p3p2/1P6/P4P2/2k1K3/3q4 w`, Ke3?? Qd2#) was rejected by one run and reported by the next, so it is not used as an example. P16.13 measures precision and recall on real games.

# Part 7: Tactics your move allowed (`allowed_tactic`, P16.12)

Parts 3 to 5 report tactics **you missed**. Many of the worst mistakes are the other way round: your move lets the opponent play one. Part 7 reports those with the same concepts and `kind: allowed_tactic`. Mates are already covered both ways by Part 6, and a piece you left hanging by Part 2.

## 1. The finding

| Field | Value |
|---|---|
| `concept` | `fork`, `pin`, `skewer` or `discovered_attack` |
| `kind` | `allowed_tactic` |
| `actual` | your move |
| `candidate` | the engine's best move in the position before your move: the one that avoided it |
| `line` | your move, then the engine's line for the opponent (from the position before your move) |
| `targets` | your pieces the tactic wins or attacks (for a fork its targets; for a pin the pinned piece; for a skewer the piece behind; for a discovered attack the discovered, second and captured targets) |

## 2. The rules

All of these must hold, on one of the moves the mistake check examines (P16.05: your mistakes and blunders, and mate plies):

1. **Your move was clearly worse:** it scores at least 150 centipawns (`MISS_THRESHOLD_CP`) below the engine's best move.
2. **The opponent's best reply is the tactic:** the second move of the engine's line for your move is a candidate of that concept for the opponent, by exactly the same geometry as Parts 3 to 5 (the code runs the same functions on the position after your move, where the opponent is to move).
3. **It wins material:** the opponent's line (10 plies) is legal and captures one of the targets with a net gain of at least 2 pawns, or forces mate in 3 or more. Mates in 1 or 2 are reported by Part 6 instead.
4. The concepts are tried in the order fork, pin, skewer, discovered attack; the first that matches is reported (one allowed finding per move).

No extra engine search is needed: the line of the move you played is already computed for every detector.

In the mistake check, missed tactics come first (`DETECTORS`: mate, fork, pin, skewer, discovered attack, allowed, hanging piece), so a move that both missed a fork and allowed a pin is named "Fork"; both findings are stored and shown.

## 3. Explanation

"On move 34 (Black), your move Kf7 allowed a pin: the opponent's bishop move Bc4 aims at your rook on d5. After Bc4 Ke7 Bxd5 …, they win about 5 pawns of material. The engine preferred Rxc5, which avoided it."

## 4. Example positions (unit tests in `tests/test_allowed.py`)

| Concept | FEN | Move played | Opponent's reply | Source |
|---|---|---|---|---|
| fork | `4k3/8/8/8/1n6/8/8/R2QK3 w - - 0 1` | Qg4 (the queen stops guarding c2) | Nc2+ then Nxa1 | *test*; with Stockfish 15.1 depth 14: reported as a fork, wins 5 |
| pin | `8/4k3/R4p2/pBPr1p1p/P6P/5P2/2b3P1/6K1 b - - 0 34` | Kf7 (onto the bishop's diagonal) | Bc4 then Bxd5 | *test*, a real-game position one move earlier; Stockfish: reported, wins 5 (Rxc5 was best) |
| skewer | `r5k1/8/8/8/8/3K4/8/4Q3 w - - 0 1` | Ke3 (in front of the queen) | Re8+ then Rxe1 | *test*; Stockfish: reported, wins 4 |
| discovered attack | `3r2k1/8/8/3n4/8/8/8/3Q3K w - - 0 1` | Kg2 | Nf4+ uncovering Rd8 on Qd1 | *test* with a scripted line; Stockfish's own best reply here is Ne3+, so the real engine reports it as an allowed **fork** |

Negative tests: a move within 150 cp of the best one; a line that never captures the target; a reply that is not a tactic; an allowed mate in 2 (left to Part 6).

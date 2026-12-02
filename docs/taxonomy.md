# Tactic taxonomy: missed knight forks

This document defines exactly what ChessLab reports as a missed knight fork. The code in `app/analysis/` (P8) must follow these rules, and the example positions below become test cases.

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

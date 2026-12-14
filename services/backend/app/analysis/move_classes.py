"""P16.03: the scoring rules of ADR 0007, on the server. The stored move class and the accuracy come from here.

Formulas from Lichess's open source, reimplemented (lila is AGPL-3.0; no code copied):
  winning chances  scalachess core/src/main/scala/eval.scala (WinPercent)
  move classes     lila modules/tree/src/main/Advice.scala
  accuracy         lila modules/analyse/src/main/AccuracyPercent.scala
apps/web/src/game/moveClasses.ts is the browser's copy; both are pinned by the same test numbers.
"""

import math
from dataclasses import dataclass

CP_CEILING = 1000
MULTIPLIER = 0.00368208


@dataclass(frozen=True)
class Score:
    """From White's point of view; exactly one of cp and mate is set. mate 0: the side to move is checkmated."""

    cp: int | None = None
    mate: int | None = None


def _clamp(x: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, x))


def winning_chances(cp: float) -> float:
    """-1 ... +1 for the side the centipawns belong to, after clamping to ±1000."""
    return 2 / (1 + math.exp(-MULTIPLIER * _clamp(cp, -CP_CEILING, CP_CEILING))) - 1


def win_percent(cp: float) -> float:
    return 50 + 50 * winning_chances(cp)


def white_cp(score: Score, white_to_move: bool) -> int:
    """Centipawns from White's view for win %; any mate counts as ±1000."""
    if score.mate is None:
        return score.cp  # type: ignore[return-value]
    if score.mate == 0:
        return -CP_CEILING if white_to_move else CP_CEILING
    return CP_CEILING if score.mate > 0 else -CP_CEILING


def _for_mover(score: Score, mover_white: bool) -> Score:
    sign = 1 if mover_white else -1
    if score.mate is None:
        return Score(cp=score.cp * sign)  # type: ignore[operator]
    return Score(mate=0 if score.mate == 0 else score.mate * sign)


def classify_move(before: Score, after: Score, mover_white: bool) -> str | None:
    """inaccuracy | mistake | blunder | None, from the scores before and after the move (White's view)."""
    b, a = _for_mover(before, mover_white), _for_mover(after, mover_white)
    if b.mate is None and a.mate is None:
        loss = winning_chances(b.cp) - winning_chances(a.cp)  # type: ignore[arg-type]
        if loss >= 0.3:
            return "blunder"
        if loss >= 0.2:
            return "mistake"
        if loss >= 0.1:
            return "inaccuracy"
        return None
    if b.mate is None and a.mate is not None and a.mate < 0:  # mate created: the mover now gets mated
        if b.cp < -999:  # type: ignore[operator]
            return "inaccuracy"
        if b.cp < -700:  # type: ignore[operator]
            return "mistake"
        return "blunder"
    if b.mate is not None and b.mate > 0 and not (a.mate is not None and a.mate >= 0):  # mate lost
        cp_after = a.cp if a.mate is None else 0
        if cp_after > 999:  # type: ignore[operator]
            return "inaccuracy"
        if cp_after > 700:  # type: ignore[operator]
            return "mistake"
        return "blunder"
    return None  # mate kept, delayed or escaped


def move_accuracy(win_before: float, win_after: float) -> float:
    if win_after >= win_before:
        return 100.0
    raw = 103.1668100711649 * math.exp(-0.04354415386753951 * (win_before - win_after)) - 3.166924740191411
    return _clamp(raw + 1, 0, 100)


def _population_sd(xs: list[float]) -> float:
    mean = sum(xs) / len(xs)
    return math.sqrt(sum((x - mean) ** 2 for x in xs) / len(xs))


def game_accuracy(scores: list[Score], white_starts: bool) -> dict[str, float | None]:
    """Per player: the mean of a volatility-weighted mean and the harmonic mean of their move accuracies.
    `scores` holds every position, the start position first."""
    n = len(scores)
    if n < 2:
        return {"white": None, "black": None}

    def white_to_move(k: int) -> bool:
        return (k % 2 == 0) == white_starts

    wp = [win_percent(white_cp(s, white_to_move(k))) for k, s in enumerate(scores)]
    size = int(_clamp((n - 1) // 10, 2, 8))
    windows = [wp[:size]] * max(0, min(size, n) - 2)
    windows += [wp] if n <= size else [wp[k : k + size] for k in range(n - size + 1)]
    weights = [_clamp(_population_sd(w), 0.5, 12) for w in windows]

    per: dict[str, list[tuple[float, float]]] = {"white": [], "black": []}
    for i in range(min(n - 1, len(weights))):
        white = white_to_move(i)
        before, after = (wp[i], wp[i + 1]) if white else (100 - wp[i], 100 - wp[i + 1])
        per["white" if white else "black"].append((move_accuracy(before, after), weights[i]))

    def combine(xs: list[tuple[float, float]]) -> float | None:
        if not xs:
            return None
        weighted = sum(a * w for a, w in xs) / sum(w for _, w in xs)
        harmonic = len(xs) / sum(1 / max(a, 1) for a, _ in xs)  # at least 1: no division by zero
        return (weighted + harmonic) / 2

    return {"white": combine(per["white"]), "black": combine(per["black"])}

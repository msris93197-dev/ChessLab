"""P16.05: name the tactic behind each mistake (ADR 0007).

The browser has already scored every move. For the player's mistakes and blunders only, run every detector on
that one position and verify with the server's engine. A mistake gets the concept of the first detector (in
DETECTORS order) that verifies something; otherwise it stays unnamed, and the review says "No pattern identified".
Pure logic: no database. Budget (ADR 0004): at most `max_checked` mistakes per game, blunders first.

P16.11: a move where the browser's scores show a missed or allowed mate in 1 or 2 is checked whatever its class (a
missed mate in a position that stays won is only an inaccuracy, which is otherwise not checked), and before every
other move.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import chess

from app.analysis.detectors import Context, Detector, detect_all
from app.analysis.engine import Evaluator
from app.analysis.mates import MAX_MATE

SEVERITY = {"blunder": 0, "mistake": 1}  # inaccuracies are not checked: too small to have a clear tactic
MATE_FIRST = -1  # P16.11: mate plies go before blunders


@dataclass
class MistakeCheck:
    findings: list[dict] = field(default_factory=list)  # tactical_evidence records
    labels: dict[int, str | None] = field(default_factory=dict)  # ply -> concept, or None = no pattern identified
    skipped: list[int] = field(default_factory=list)  # mistakes over the budget, not checked


def pick_mistakes(
    classes: dict[int, str | None], player_plies: set[int], max_checked: int, mate_plies: set[int] = frozenset()
) -> tuple[list[int], list[int]]:
    """The player's mate plies, then mistakes and blunders, most severe first, then in game order.
    Returns (to check, skipped)."""

    def severity(ply: int) -> int:
        return MATE_FIRST if ply in mate_plies else SEVERITY[classes[ply]]

    mine = sorted(
        (ply for ply, cls in classes.items() if (cls in SEVERITY or ply in mate_plies) and ply in player_plies),
        key=lambda ply: (severity(ply), ply),
    )
    return sorted(mine[:max_checked]), sorted(mine[max_checked:])


def mate_plies(scores: dict[int, tuple[int | None, int | None]], white_starts: bool) -> set[int]:
    """P16.11: plies where the browser's scores show a mate in 1..MAX_MATE that the mover missed or allowed.
    scores: ply -> (mate_before, mate_after), from White's point of view, as stored in move_evals."""
    found = set()
    for ply, (before, after) in scores.items():
        sign = 1 if (ply % 2 == 0) == white_starts else -1  # +1 when White made this move
        had = before * sign if before is not None else None  # > 0: the mover could mate
        now = after * sign if after is not None else None  # > 0: the mover still mates; < 0: the mover gets mated
        missed = had is not None and 0 < had <= MAX_MATE and not (now is not None and now >= 0)
        allowed = now is not None and -MAX_MATE <= now < 0 and not (had is not None and had < 0)
        if missed or allowed:
            found.add(ply)
    return found


def check_mistakes(
    initial_fen: str,
    moves_uci: list[str],
    player_color: str,
    classes: dict[int, str | None],
    evaluator: Evaluator,
    max_checked: int = 12,
    max_candidates: int = 3,
    detectors: dict[str, Detector] | None = None,
    should_continue: Callable[[int, int], bool] = lambda done, total: True,
    mates: set[int] = frozenset(),
) -> MistakeCheck:
    us = chess.WHITE if player_color == "white" else chess.BLACK
    board = chess.Board(initial_fen)
    player_plies = {i for i in range(len(moves_uci)) if (i % 2 == 0) == (board.turn == us)}
    to_check, skipped = pick_mistakes(classes, player_plies, max_checked, mates)
    result = MistakeCheck(skipped=skipped)
    wanted = set(to_check)
    for ply, uci in enumerate(moves_uci):
        move = chess.Move.from_uci(uci)
        if ply in wanted:
            if not should_continue(len(result.labels), len(to_check)):
                break
            findings = detect_all(Context(board, ply, move, evaluator, max_candidates), detectors)
            result.findings.extend(findings)
            # detect_all runs the detectors in DETECTORS order, so the first finding names the move (P16.11: a
            # detector may report more than one concept, e.g. mate or back_rank_mate).
            result.labels[ply] = findings[0]["concept"] if findings else None
        board.push(move)
    return result

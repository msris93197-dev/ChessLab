"""P16.05: name the tactic behind each mistake (ADR 0007).

The browser has already scored every move. For the player's mistakes and blunders only, run every detector on
that one position and verify with the server's engine. A mistake gets the concept of the first detector (in
DETECTORS order) that verifies something; otherwise it stays unnamed, and the review says "No pattern identified".
Pure logic: no database. Budget (ADR 0004): at most `max_checked` mistakes per game, blunders first.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import chess

from app.analysis.detectors import DETECTORS, Context, Detector, detect_all
from app.analysis.engine import Evaluator

SEVERITY = {"blunder": 0, "mistake": 1}  # inaccuracies are not checked: too small to have a clear tactic


@dataclass
class MistakeCheck:
    findings: list[dict] = field(default_factory=list)  # tactical_evidence records
    labels: dict[int, str | None] = field(default_factory=dict)  # ply -> concept, or None = no pattern identified
    skipped: list[int] = field(default_factory=list)  # mistakes over the budget, not checked


def pick_mistakes(classes: dict[int, str | None], player_plies: set[int], max_checked: int) -> tuple[list[int], list[int]]:
    """The player's mistakes and blunders, most severe first, then in game order. Returns (to check, skipped)."""
    mine = sorted(
        (ply for ply, cls in classes.items() if cls in SEVERITY and ply in player_plies),
        key=lambda ply: (SEVERITY[classes[ply]], ply),
    )
    return sorted(mine[:max_checked]), sorted(mine[max_checked:])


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
) -> MistakeCheck:
    us = chess.WHITE if player_color == "white" else chess.BLACK
    board = chess.Board(initial_fen)
    player_plies = {i for i in range(len(moves_uci)) if (i % 2 == 0) == (board.turn == us)}
    to_check, skipped = pick_mistakes(classes, player_plies, max_checked)
    result = MistakeCheck(skipped=skipped)
    wanted = set(to_check)
    order = list(detectors or DETECTORS)
    for ply, uci in enumerate(moves_uci):
        move = chess.Move.from_uci(uci)
        if ply in wanted:
            if not should_continue(len(result.labels), len(to_check)):
                break
            findings = detect_all(Context(board, ply, move, evaluator, max_candidates), detectors)
            result.findings.extend(findings)
            concepts = {f["concept"] for f in findings}
            result.labels[ply] = next((c for c in order if c in concepts), None)
        board.push(move)
    return result

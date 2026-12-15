"""Walks one game and produces evidence records for missed knight forks and hanging pieces (the whole-game scan).

Pure logic: no database, no HTTP. The worker handler feeds it a game and an evaluator and saves the output.
P16.05: the record builders moved to detectors.py, so the mistake check (mistakes.py) can reuse them.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import chess

from app.analysis.detectors import Context, best_fork, fork_record, hanging_findings, san_line
from app.analysis.engine import Evaluator

# Unchanged in P16.05: the scan finds the same things. The mistake check (mistakes.py) stores its findings in the same
# run. A new version means every game is analysed again (python -m app.backfill on each database).
PIPELINE_VERSION = "forks-hanging-v1"

__all__ = ["PIPELINE_VERSION", "AnalysisResult", "analyze_game", "san_line"]


@dataclass
class AnalysisResult:
    findings: list[dict] = field(default_factory=list)
    positions_total: int = 0
    positions_analyzed: int = 0
    complete: bool = True


def analyze_game(
    initial_fen: str,
    moves_uci: list[str],
    player_color: str,
    evaluator: Evaluator,
    should_continue: Callable[[int, int], bool] = lambda done, total: True,
    max_candidates: int = 3,
) -> AnalysisResult:
    us = chess.WHITE if player_color == "white" else chess.BLACK
    board = chess.Board(initial_fen)
    result = AnalysisResult()
    result.positions_total = sum(1 for i in range(len(moves_uci)) if (i % 2 == 0) == (board.turn == us))
    previous_key = None
    for ply, uci in enumerate(moves_uci):
        move = chess.Move.from_uci(uci)
        if board.turn == us:
            if not should_continue(result.positions_analyzed, result.positions_total):
                result.complete = False
                break
            ctx = Context(board, ply, move, evaluator, max_candidates)
            best = best_fork(ctx)
            if best is not None:
                key = (best.candidate.move.uci(), frozenset(t.square for t in best.candidate.targets))
                # The same unresolved fork on consecutive turns is ONE missed idea, not several.
                if key != previous_key:
                    result.findings.append(fork_record(ctx, best))
                previous_key = key
            else:
                previous_key = None
            result.findings.extend(hanging_findings(ctx))
            result.positions_analyzed += 1
        board.push(move)
    return result

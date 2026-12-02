"""Step 2 of diagnosis: VERIFY that a fork candidate was a real, missed opportunity.

All three must hold:
  1. Benefit: in the engine's best line, we actually capture one of the forked (non-king) targets
     and end up with >= MIN_MATERIAL_GAIN more material, or the line forces mate.
  2. Legality: every move of the line is legal when replayed (guards against bad data).
  3. Missed: the candidate scores >= MISS_THRESHOLD_CP better than the move actually played,
     both measured from the same side's point of view with the same search limits.
"""

from dataclasses import dataclass

import chess

from app.analysis.engine import Evaluator, MoveEval
from app.analysis.forks import ForkCandidate
from app.analysis.material import VALUES, balance

MISS_THRESHOLD_CP = 150
MIN_MATERIAL_GAIN = 2
LINE_PLIES = 10


@dataclass
class VerifiedFork:
    candidate: ForkCandidate
    cand_eval: MoveEval
    actual_eval: MoveEval
    line: list[chess.Move]
    material_gain: int

    @property
    def gap(self) -> int:
        return self.cand_eval.cp - self.actual_eval.cp


def line_benefit(board: chess.Board, candidate: ForkCandidate, line: list[chess.Move]) -> tuple[bool, int] | None:
    """Replays the line. Returns (captured_a_target, material_gain) or None if the line is illegal."""
    us = board.turn
    replay = board.copy()
    start = balance(replay, us)
    target_squares = {t.square for t in candidate.targets if t.piece_type != chess.KING}
    captured_target = False
    for move in line:
        if move not in replay.legal_moves:
            return None
        if replay.turn == us and move.to_square in target_squares and replay.is_capture(move):
            captured_target = True
        replay.push(move)
    gain = balance(replay, us) - start
    # If the line stops right after OUR capture and the opponent can recapture, assume they will.
    if line and replay.turn != us:
        last = line[-1]
        if replay.attackers(not us, last.to_square):
            piece = replay.piece_at(last.to_square)
            if piece is not None:
                gain -= VALUES[piece.piece_type]
    return captured_target, gain


def verify_fork(
    board: chess.Board,
    candidate: ForkCandidate,
    actual_eval: MoveEval,
    evaluator: Evaluator,
) -> VerifiedFork | None:
    cand_eval = evaluator.eval_move(board, candidate.move)
    line = cand_eval.pv[:LINE_PLIES]
    if not line or line[0] != candidate.move:
        return None
    benefit = line_benefit(board, candidate, line)
    if benefit is None:
        return None
    captured_target, gain = benefit
    forced_mate = cand_eval.mate is not None and cand_eval.mate > 0
    if not forced_mate and not (captured_target and gain >= MIN_MATERIAL_GAIN):
        return None
    verified = VerifiedFork(candidate, cand_eval, actual_eval, line, gain)
    if verified.gap < MISS_THRESHOLD_CP:
        return None  # the move played was about as good: not a mistake
    return verified

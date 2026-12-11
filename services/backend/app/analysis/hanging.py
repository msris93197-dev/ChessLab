"""Hanging pieces: "your move let the opponent win material by a capture" (docs/taxonomy.md, Part 2).

Two steps, like the fork detector:
  1. hanging_candidate(): a cheap rule-based filter. No engine call. Most moves stop here.
  2. find_hanging(): engine-verified rules on the few candidates.

Evidence type built here: left_piece_capturable. The mirror type, missed_profitable_capture,
is defined in the taxonomy but not built yet; the two are never mixed.
"""

from dataclasses import dataclass

import chess

from app.analysis.engine import Evaluator, MoveEval
from app.analysis.material import VALUES, balance

BLUNDER_THRESHOLD_CP = 200  # rule 1: the best move must be at least this much better
LINE_PLIES = 6  # rule 4: replay this many plies of the engine line, starting with our move
MIN_LOSS = 2  # rule 4: we must end at least this many pawns down


@dataclass
class HangingFinding:
    square: chess.Square  # where our piece was captured
    piece_type: chess.PieceType  # what was captured
    capture: chess.Move  # the opponent's capturing reply
    material_loss: int  # pawns lost over the line
    gap_cp: int  # best move score minus played move score
    actual_eval: MoveEval
    best_eval: MoveEval


def is_hanging_capture(after: chess.Board, capture: chess.Move, us: chess.Color) -> bool:
    """Rule 3 on the board AFTER our move: the capture takes one of our pieces that is
    undefended, or the capturing piece is cheaper than it."""
    if not after.is_capture(capture) or after.is_en_passant(capture):
        return False  # en passant only ever wins a pawn
    victim = after.piece_at(capture.to_square)
    attacker = after.piece_at(capture.from_square)
    if victim is None or attacker is None or victim.color != us:
        return False
    undefended = not after.attackers(us, capture.to_square)
    cheaper_attacker = VALUES[attacker.piece_type] < VALUES[victim.piece_type]
    return undefended or cheaper_attacker


def hanging_candidate(board: chess.Board, move: chess.Move) -> bool:
    """Cheap filter (no engine): after `move`, can the opponent capture one of our pieces worth
    at least MIN_LOSS that is undefended or attacked by a cheaper piece? Pawns never start a finding,
    because losing one pawn is below the threshold."""
    us = board.turn
    after = board.copy(stack=False)
    after.push(move)
    for reply in after.legal_moves:
        if not after.is_capture(reply) or after.is_en_passant(reply):
            continue
        victim = after.piece_at(reply.to_square)
        if victim is None or VALUES[victim.piece_type] < MIN_LOSS:
            continue
        if is_hanging_capture(after, reply, us):
            return True
    return False


def find_hanging(board: chess.Board, actual: chess.Move, actual_eval: MoveEval, best_eval: MoveEval) -> HangingFinding | None:
    """board = position BEFORE our move. actual_eval.pv = [our move, their best reply, ...]."""
    us = board.turn
    gap = best_eval.cp - actual_eval.cp
    # Rule 1: clearly worse. A sacrifice the engine approves of stops here.
    if gap < BLUNDER_THRESHOLD_CP or len(actual_eval.pv) < 2 or actual_eval.pv[0] != actual:
        return None
    after = board.copy()
    after.push(actual)
    reply = actual_eval.pv[1]
    # Rule 2: the punishment is a capture. Rule 3: of a hanging piece.
    if reply not in after.legal_moves or not is_hanging_capture(after, reply, us):
        return None
    victim = after.piece_at(reply.to_square)
    # Rules 4 and 5: replay the line; every move must be legal and the loss must survive it.
    replay = board.copy()
    start = balance(replay, us)
    for move in actual_eval.pv[:LINE_PLIES]:
        if move not in replay.legal_moves:
            return None
        replay.push(move)
    loss = start - balance(replay, us)
    if loss < MIN_LOSS:
        return None
    return HangingFinding(reply.to_square, victim.piece_type, reply, loss, gap, actual_eval, best_eval)


def detect_hanging(board: chess.Board, move: chess.Move, evaluator: Evaluator) -> HangingFinding | None:
    """Filter first; only candidates cost engine calls (one for the move played, one for the best move)."""
    if not hanging_candidate(board, move):
        return None
    actual_eval = evaluator.eval_move(board, move)
    best_eval = evaluator.eval_best(board)
    return find_hanging(board, move, actual_eval, best_eval)

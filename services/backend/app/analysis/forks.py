"""Step 1 of diagnosis: cheap CANDIDATE generation for knight forks.

A candidate is only geometry: "this knight move attacks two or more worthwhile targets".
It is deliberately generous. Whether the fork actually WORKS is decided later, in verify.py,
because geometry cannot see a capturable knight, a counter-check, or a defended target.
"""

from dataclasses import dataclass

import chess

from app.analysis.material import VALUES


@dataclass(frozen=True)
class Target:
    square: chess.Square
    piece_type: chess.PieceType

    def to_json(self) -> dict:
        return {"square": chess.square_name(self.square), "piece": chess.piece_name(self.piece_type)}


@dataclass(frozen=True)
class ForkCandidate:
    move: chess.Move
    targets: tuple[Target, ...]


def is_worthwhile_target(board_after: chess.Board, square: chess.Square, piece: chess.Piece) -> bool:
    """King, anything worth more than a knight, or an undefended minor piece. Pawns never count."""
    if piece.piece_type == chess.PAWN:
        return False
    if piece.piece_type == chess.KING:
        return True
    if VALUES[piece.piece_type] > VALUES[chess.KNIGHT]:
        return True
    defenders = board_after.attackers(piece.color, square)
    return len(defenders) == 0


def knight_fork_candidates(board: chess.Board) -> list[ForkCandidate]:
    """All legal knight moves for the side to move that attack >= 2 worthwhile targets."""
    us = board.turn
    candidates: list[ForkCandidate] = []
    for move in board.legal_moves:  # legal_moves already excludes pinned knights
        if board.piece_type_at(move.from_square) != chess.KNIGHT:
            continue
        after = board.copy(stack=False)
        after.push(move)
        targets = []
        for square in after.attacks(move.to_square):
            piece = after.piece_at(square)
            if piece is None or piece.color == us:
                continue
            if is_worthwhile_target(after, square, piece):
                targets.append(Target(square, piece.piece_type))
        if len(targets) >= 2:
            candidates.append(ForkCandidate(move, tuple(targets)))
    # Most valuable target sets first, so a budget cap keeps the most promising ideas.
    candidates.sort(key=lambda c: -sum(VALUES[t.piece_type] or 100 for t in c.targets))
    return candidates

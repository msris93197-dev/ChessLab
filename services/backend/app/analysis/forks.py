"""Step 1 of diagnosis: cheap CANDIDATE generation for forks by any piece (P16.07; knights only before that).

A candidate is only geometry: "this move puts a piece where it attacks two or more worthwhile targets".
It is deliberately generous. Whether the fork actually WORKS is decided later, in verify.py, because geometry
cannot see a capturable forking piece, a counter-check, or a defended target.
"""

from dataclasses import dataclass

import chess

from app.analysis.material import VALUES

ALL_PIECES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)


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
    piece_type: chess.PieceType = chess.KNIGHT  # the forking piece

    @property
    def piece(self) -> str:
        return chess.piece_name(self.piece_type)


def is_worthwhile_target(board_after: chess.Board, square: chess.Square, piece: chess.Piece, forker: chess.PieceType) -> bool:
    """A piece worth attacking with `forker`. Pawns never count; the king always does. Otherwise it must be worth
    more than the forking piece, or be undefended (then even an equal or smaller piece is simply lost).
    A king can only take undefended pieces, so a king fork needs undefended targets."""
    if piece.piece_type == chess.PAWN:
        return False
    if piece.piece_type == chess.KING:
        return forker != chess.KING
    undefended = len(board_after.attackers(piece.color, square)) == 0
    if forker == chess.KING:
        return undefended
    return VALUES[piece.piece_type] > VALUES[forker] or undefended


def queen_can_be_taken_or_traded(after: chess.Board, square: chess.Square, us: chess.Color) -> bool:
    """True if the opponent can take the queen on `square` with any piece but the king (losing the queen, or trading it
    for theirs), or with the king because nothing defends it."""
    defended = after.is_attacked_by(us, square)
    return any(after.piece_type_at(a) != chess.KING or not defended for a in after.attackers(not us, square))


def fork_candidates(board: chess.Board, pieces: tuple[chess.PieceType, ...] = ALL_PIECES) -> list[ForkCandidate]:
    """All legal moves of the given piece types (by default every piece) for the side to move that attack at least
    two worthwhile targets. A queen "fork" in which a target can simply take the queen is left out: that is a queen
    offered, not a fork (docs/taxonomy.md, Part 3)."""
    us = board.turn
    candidates: list[ForkCandidate] = []
    for move in board.legal_moves:  # legal_moves already excludes pinned pieces
        forker = board.piece_type_at(move.from_square)
        if forker not in pieces:
            continue
        after = board.copy(stack=False)
        after.push(move)
        moved = after.piece_type_at(move.to_square)  # differs from `forker` after a promotion
        targets = []
        for square in after.attacks(move.to_square):
            piece = after.piece_at(square)
            if piece is None or piece.color == us:
                continue
            if is_worthwhile_target(after, square, piece, moved):
                targets.append(Target(square, piece.piece_type))
        if len(targets) < 2:
            continue
        if moved == chess.QUEEN and queen_can_be_taken_or_traded(after, move.to_square, us):
            continue
        candidates.append(ForkCandidate(move, tuple(targets), moved))
    # Most valuable target sets first, so a budget cap keeps the most promising ideas.
    candidates.sort(key=lambda c: -sum(VALUES[t.piece_type] or 100 for t in c.targets))
    return candidates


def knight_fork_candidates(board: chess.Board) -> list[ForkCandidate]:
    """Knight moves only: the P8 detector, kept for the evaluation scripts that measure each piece separately."""
    return fork_candidates(board, (chess.KNIGHT,))

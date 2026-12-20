"""P16.09: CANDIDATE generation for missed pins and skewers (docs/taxonomy.md, Part 4).

Geometry only, like forks.py. After our bishop, rook or queen moves, walk each line it moves along from its new
square. The first piece met must be an enemy piece (the FRONT piece) and the next piece on the same line, after
empty squares only, must be an enemy piece too (the BACK piece):

    pin     the BACK piece is worth more than the FRONT piece (BACK = king: an absolute pin).
            The FRONT piece cannot move away without exposing the BACK piece, so it is the piece to win.
    skewer  the FRONT piece is worth more than the BACK piece (usually the king or the queen).
            The FRONT piece has to move, and the BACK piece is won.

Pawns are never FRONT or BACK, and pieces of equal value (a rook in front of a rook) are neither. A move that is
itself checkmate is left to the mate concept (P16.11), even if it also lines pieces up. Whether the idea
actually wins material is decided by the engine (verify.py), exactly as for forks.
"""

from dataclasses import dataclass

import chess

from app.analysis.forks import Target

# Pieces compared by value; the king outranks everything.
RANK = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
DIAGONALS = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
STRAIGHTS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
LINES = {chess.BISHOP: DIAGONALS, chess.ROOK: STRAIGHTS, chess.QUEEN: DIAGONALS + STRAIGHTS}


@dataclass(frozen=True)
class LineCandidate:
    move: chess.Move
    kind: str  # "pin" | "skewer"
    piece_type: chess.PieceType  # our bishop, rook or queen
    front: Target
    back: Target

    @property
    def piece(self) -> str:
        return chess.piece_name(self.piece_type)

    @property
    def targets(self) -> tuple[Target, ...]:
        """The piece the idea wins: the pinned piece for a pin, the piece behind for a skewer."""
        return (self.front,) if self.kind == "pin" else (self.back,)


def pieces_on_line(board: chess.Board, start: chess.Square, step: tuple[int, int]) -> list[chess.Square]:
    """The first two occupied squares on the line from `start` (not included) in direction `step`."""
    found: list[chess.Square] = []
    file, rank = chess.square_file(start), chess.square_rank(start)
    while len(found) < 2:
        file, rank = file + step[0], rank + step[1]
        if not (0 <= file < 8 and 0 <= rank < 8):
            break
        square = chess.square(file, rank)
        if board.piece_at(square) is not None:
            found.append(square)
    return found


def line_candidates(board: chess.Board) -> list[LineCandidate]:
    """Every legal bishop, rook or queen move of the side to move that creates a pin or a skewer."""
    us = board.turn
    out: list[LineCandidate] = []
    for move in board.legal_moves:
        mover = board.piece_type_at(move.from_square)
        if mover not in LINES or move.promotion:
            continue
        after = board.copy(stack=False)
        after.push(move)
        if after.is_checkmate():
            continue
        for step in LINES[mover]:
            squares = pieces_on_line(after, move.to_square, step)
            if len(squares) < 2:
                continue
            front, back = (after.piece_at(s) for s in squares)
            if front.color == us or back.color == us or chess.PAWN in (front.piece_type, back.piece_type):
                continue
            if RANK[back.piece_type] > RANK[front.piece_type]:
                kind = "pin"
            elif RANK[front.piece_type] > RANK[back.piece_type]:
                kind = "skewer"
            else:
                continue
            out.append(
                LineCandidate(move, kind, mover, Target(squares[0], front.piece_type), Target(squares[1], back.piece_type))
            )
    # Most valuable piece to win first, so the budget cap keeps the most promising ideas.
    out.sort(key=lambda c: -RANK[c.targets[0].piece_type])
    return out

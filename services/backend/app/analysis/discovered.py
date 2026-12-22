"""P16.10: CANDIDATE generation for missed discovered attacks (docs/taxonomy.md, Part 5).

Geometry only, like forks.py and pins.py. One of our pieces (the MOVING piece) stands on a line between our bishop,
rook or queen (the LINE piece) and an enemy piece (the TARGET), with nothing else in between. When the moving piece
steps off that line, the line piece suddenly attacks the target. It is a candidate only if it makes TWO threats at
once, because a single new attack can usually be met:

  the discovered threat  the TARGET is the king (discovered check), a piece worth more than the line piece, or an
                         undefended piece (never a pawn);
  plus a second threat   the moving piece captures a piece (not a pawn), or attacks a target as defined for forks
                         (docs/taxonomy.md, Part 3), the king included. A double check on the king that is already
                         the discovered target is not a second threat: nothing else is attacked.

A move that captures the discovered target itself is just a capture, not a discovered attack.

The engine then decides whether the double threat really wins material (verify.py), as for every other tactic.
"""

from dataclasses import dataclass

import chess

from app.analysis.forks import Target, is_worthwhile_target
from app.analysis.pins import DIAGONALS, LINES, RANK, STRAIGHTS


@dataclass(frozen=True)
class DiscoveredCandidate:
    move: chess.Move
    piece_type: chess.PieceType  # the moving piece
    line_square: chess.Square  # our bishop, rook or queen whose line opens
    line_type: chess.PieceType
    discovered: Target  # what the line piece now attacks
    second: tuple[Target, ...]  # what the moving piece attacks from its new square (the king when it gives check)
    captured: Target | None  # the piece (not a pawn) the moving piece takes, if any
    check: bool  # the move gives check (by either piece)

    @property
    def piece(self) -> str:
        return chess.piece_name(self.piece_type)

    @property
    def line_piece(self) -> str:
        return chess.piece_name(self.line_type)

    @property
    def targets(self) -> tuple[Target, ...]:
        """Every piece the double threat can win; the engine line must capture one of them (verify.py)."""
        return (self.discovered, *self.second, *([self.captured] if self.captured else []))


def first_piece(board: chess.Board, start: chess.Square, step: tuple[int, int]) -> chess.Square | None:
    file, rank = chess.square_file(start), chess.square_rank(start)
    while True:
        file, rank = file + step[0], rank + step[1]
        if not (0 <= file < 8 and 0 <= rank < 8):
            return None
        square = chess.square(file, rank)
        if board.piece_at(square) is not None:
            return square


def on_segment(a: chess.Square, b: chess.Square, square: chess.Square) -> bool:
    """Is `square` strictly between a and b on their line?"""
    return square in chess.SquareSet(chess.between(a, b))


def discovered_candidates(board: chess.Board) -> list[DiscoveredCandidate]:
    us = board.turn
    out: list[DiscoveredCandidate] = []
    for move in board.legal_moves:
        start = move.from_square
        for step in DIAGONALS + STRAIGHTS:
            behind = first_piece(board, start, (-step[0], -step[1]))
            ahead = first_piece(board, start, step)
            if behind is None or ahead is None:
                continue
            line, target = board.piece_at(behind), board.piece_at(ahead)
            if line.color != us or target.color == us or line.piece_type not in LINES:
                continue
            if step not in LINES[line.piece_type]:
                continue  # a bishop does not see along a file, a rook not along a diagonal
            if on_segment(behind, ahead, move.to_square) or move.to_square == ahead:
                continue  # the moving piece stays on the line (nothing is uncovered) or takes the target itself
            after = board.copy(stack=False)
            after.push(move)
            if ahead not in after.attacks(behind) or after.is_checkmate():
                continue  # nothing uncovered, or a mate in one (the mate concept, P16.11)
            if target.piece_type == chess.PAWN:
                continue
            worthwhile = (
                target.piece_type == chess.KING
                or RANK[target.piece_type] > RANK[line.piece_type]
                or not after.attackers(target.color, ahead)
            )
            if not worthwhile:
                continue
            moved = after.piece_type_at(move.to_square)
            second = []
            for square in after.attacks(move.to_square):
                piece = after.piece_at(square)
                if piece is not None and piece.color != us and square != ahead:
                    if is_worthwhile_target(after, square, piece, moved):
                        second.append(Target(square, piece.piece_type))
            taken = board.piece_at(move.to_square)
            captured = Target(move.to_square, taken.piece_type) if taken and taken.piece_type != chess.PAWN else None
            if not (second or captured):
                continue  # the second threat must come from the moving piece; a lone discovered check is not enough
            # (a check by the moving piece puts the king in `second`, so double check counts as a second threat)
            discovered = Target(ahead, target.piece_type)
            out.append(
                DiscoveredCandidate(
                    move,
                    board.piece_type_at(start),
                    behind,
                    line.piece_type,
                    discovered,
                    tuple(second),
                    captured,
                    after.is_check(),
                )
            )
    out.sort(key=lambda c: -sum(RANK[t.piece_type] for t in c.targets))
    # A move can open two lines at once; keep its most valuable version only, so the engine budget is not spent twice.
    seen: set[chess.Move] = set()
    unique = []
    for candidate in out:
        if candidate.move not in seen:
            seen.add(candidate.move)
            unique.append(candidate)
    return unique

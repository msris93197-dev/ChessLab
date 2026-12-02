"""Material counting in pawn units. Material is NOT the same thing as an engine's centipawn score."""

import chess

VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def material(board: chess.Board, color: chess.Color) -> int:
    return sum(len(board.pieces(piece_type, color)) * value for piece_type, value in VALUES.items())


def balance(board: chess.Board, color: chess.Color) -> int:
    """Positive = `color` has more material."""
    return material(board, color) - material(board, not color)

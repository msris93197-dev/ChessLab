"""Server-side puzzle grading. The solution never leaves the server until the solver earns it."""

from dataclasses import dataclass

import chess

CONCEPT_HINTS = {
    "fork": "Look for one move that attacks two pieces at once.",
    "pin": "Look for a piece that cannot move without exposing a more valuable piece behind it.",
    "skewer": "Attack a valuable piece so that the piece behind it is left exposed.",
    "discovered_attack": "Move one of your pieces out of the way so that another one attacks, and make a threat with it.",
    "mate": "There is a forced checkmate. Look at every check first.",
    "back_rank_mate": "The king is shut in on its back rank by its own pieces.",
    "hanging_piece": "One of your opponent's pieces is not properly protected.",
}


class IllegalMove(ValueError):
    pass


@dataclass
class GradeResult:
    outcome: str  # correct | solved | incorrect
    fen: str  # position the solver should now see
    next_index: int  # how far into the solution we are
    opponent_reply: str | None = None


def board_at(playable_fen: str, solution: list[str], index: int) -> chess.Board:
    board = chess.Board(playable_fen)
    for uci in solution[:index]:
        board.push_uci(uci)
    return board


def grade_move(playable_fen: str, solution: list[str], index: int, submitted_uci: str) -> GradeResult:
    """solution = [solver, opponent, solver, ...]; index always points at a solver move."""
    board = board_at(playable_fen, solution, index)
    try:
        move = chess.Move.from_uci(submitted_uci)
    except ValueError as exc:
        raise IllegalMove(submitted_uci) from exc
    if move not in board.legal_moves:
        raise IllegalMove(submitted_uci)

    expected = solution[index]
    board.push(move)
    # Any checkmate is accepted, even if it differs from the stored line.
    if board.is_checkmate():
        return GradeResult("solved", board.fen(), len(solution))
    if submitted_uci != expected:
        return GradeResult("incorrect", board_at(playable_fen, solution, index).fen(), index)

    index += 1
    if index >= len(solution):
        return GradeResult("solved", board.fen(), index)
    reply = solution[index]
    board.push_uci(reply)  # the server plays the opponent's forced answer
    index += 1
    if index >= len(solution):
        return GradeResult("solved", board.fen(), index, reply)
    return GradeResult("correct", board.fen(), index, reply)


def hint_for(playable_fen: str, solution: list[str], index: int, level: int, concept: str) -> str:
    board = board_at(playable_fen, solution, index)
    move = chess.Move.from_uci(solution[index])
    if level <= 1:
        return CONCEPT_HINTS.get(concept, "Look for checks, captures and threats.")
    if level == 2:
        piece = board.piece_at(move.from_square)
        name = chess.piece_name(piece.piece_type) if piece else "piece"
        return f"Move your {name} on {chess.square_name(move.from_square)}."
    return f"The move is {board.san(move)}."

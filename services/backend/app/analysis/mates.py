"""P16.11: missed and allowed checkmates in 1 or 2 moves, and back-rank mates (docs/taxonomy.md, Part 6).

The proof is the engine line itself: a finding is stored only if the line, replayed move by move, is legal and ends
in checkmate on the board. No geometry guesses are needed, so there is no candidate step.

  missed   before your move the engine found a forced mate in 1 or 2 for you, and the move you played does not
           keep any forced mate.
  allowed  after your move the opponent has a forced mate in 1 or 2, and some other move would have avoided it.
  back rank  the final position is mate by a rook or queen along the mated king's first rank, with the king shut in
           by its own pieces on the rank in front of it. Stored as the concept back_rank_mate instead of mate.
"""

from dataclasses import dataclass

import chess

from app.analysis.engine import MoveEval

MAX_MATE = 2  # mate in 1 or 2 moves; longer mates are not explained (the engine score still shows them)


@dataclass(frozen=True)
class MateFinding:
    kind: str  # "missed" | "allowed"
    mate_in: int
    line: list[chess.Move]  # from the position before your move: missed = the mating line; allowed = your move + mate
    final: chess.Board  # the checkmate position
    back_rank: bool

    @property
    def concept(self) -> str:
        return "back_rank_mate" if self.back_rank else "mate"


def replay_to_mate(board: chess.Board, line: list[chess.Move], plies: int) -> chess.Board | None:
    """The position after `plies` moves of `line` if every move is legal and it is checkmate; otherwise None."""
    if len(line) < plies:
        return None
    replay = board.copy()
    for move in line[:plies]:
        if move not in replay.legal_moves:
            return None
        replay.push(move)
    return replay if replay.is_checkmate() else None


def is_back_rank_mate(final: chess.Board) -> bool:
    mated = final.turn
    king = final.king(mated)
    back = 0 if mated == chess.WHITE else 7
    if king is None or chess.square_rank(king) != back:
        return False
    checkers = list(final.checkers())
    if not checkers or any(
        final.piece_type_at(s) not in (chess.ROOK, chess.QUEEN) or chess.square_rank(s) != back for s in checkers
    ):
        return False
    forward = back + (1 if mated == chess.WHITE else -1)
    file = chess.square_file(king)
    squares = [chess.square(f, forward) for f in (file - 1, file, file + 1) if 0 <= f < 8]
    own = [s for s in squares if (p := final.piece_at(s)) is not None and p.color == mated]
    return bool(own) and all(s in own or final.is_attacked_by(not mated, s) for s in squares)


def missed_mate(board: chess.Board, played: chess.Move, actual: MoveEval, best: MoveEval) -> MateFinding | None:
    if best.mate is None or not 0 < best.mate <= MAX_MATE or not best.pv or best.pv[0] == played:
        return None
    if actual.mate is not None and actual.mate > 0:
        return None  # the move played still mates by force (maybe more slowly): nothing was missed
    final = replay_to_mate(board, best.pv, 2 * best.mate - 1)
    if final is None:
        return None
    return MateFinding("missed", best.mate, best.pv[: 2 * best.mate - 1], final, is_back_rank_mate(final))


def allowed_mate(board: chess.Board, played: chess.Move, actual: MoveEval, best: MoveEval) -> MateFinding | None:
    if actual.mate is None or not -MAX_MATE <= actual.mate < 0:
        return None
    if best.mate is not None and best.mate < 0:
        return None  # every move gets mated: the position was already lost, your move did not allow it
    plies = 2 * -actual.mate  # your move, then the opponent's mate in N
    line = actual.pv if actual.pv and actual.pv[0] == played else [played, *actual.pv]
    final = replay_to_mate(board, line, plies)
    if final is None:
        return None
    return MateFinding("allowed", -actual.mate, line[:plies], final, is_back_rank_mate(final))

"""Positive AND negative examples, written before trusting the detector."""

import chess

from app.analysis.engine import MoveEval
from app.analysis.forks import knight_fork_candidates
from app.analysis.pipeline import analyze_game
from app.analysis.verify import verify_fork


class FakeEvaluator:
    """Returns scripted evaluations: {(fen, uci): MoveEval}. Unknown moves score 0 with a 1-move PV."""

    name = "fake"
    limits = {"depth": 12}

    def __init__(self, scripted: dict):
        self.scripted = scripted

    def eval_move(self, board: chess.Board, move: chess.Move) -> MoveEval:
        return self.scripted.get((board.fen(), move.uci()), MoveEval(cp=0, mate=None, pv=[move]))


def moves(*ucis: str) -> list[chess.Move]:
    return [chess.Move.from_uci(u) for u in ucis]


FORK_KING_ROOK = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"  # Nc7+ forks Ke8 and Ra8


def test_finds_royal_fork_candidate():
    found = {c.move.uci(): c for c in knight_fork_candidates(chess.Board(FORK_KING_ROOK))}
    assert "d5c7" in found
    pieces = sorted(t.piece_type for t in found["d5c7"].targets)
    assert pieces == [chess.ROOK, chess.KING]


def test_single_target_is_not_a_fork():
    found = {c.move.uci() for c in knight_fork_candidates(chess.Board(FORK_KING_ROOK))}
    assert "d5f6" not in found  # check, but only the king is attacked


def test_defended_minor_pieces_are_not_targets():
    board = chess.Board("8/3k4/2b1b3/8/8/1N6/8/4K3 w - - 0 1")  # Nd4 hits two bishops the king defends
    assert knight_fork_candidates(board) == []


def test_undefended_minor_pieces_are_targets():
    board = chess.Board("7k/8/2b1b3/8/8/1N6/8/4K3 w - - 0 1")
    assert "b3d4" in {c.move.uci() for c in knight_fork_candidates(board)}


def test_pinned_knight_cannot_fork():
    board = chess.Board("4r1k1/8/8/1q6/r7/8/4N3/4K3 w - - 0 1")  # Ne2 pinned by Re8
    assert knight_fork_candidates(board) == []


def test_same_position_without_pin_forks():
    board = chess.Board("6kr/8/8/1q6/r7/8/4N3/4K3 w - - 0 1")
    assert "e2c3" in {c.move.uci() for c in knight_fork_candidates(board)}


def test_verified_fork_wins_the_rook():
    board = chess.Board(FORK_KING_ROOK)
    candidate = next(c for c in knight_fork_candidates(board) if c.move.uci() == "d5c7")
    evaluator = FakeEvaluator({(board.fen(), "d5c7"): MoveEval(cp=500, mate=None, pv=moves("d5c7", "e8d7", "c7a8"))})
    actual = MoveEval(cp=0, mate=None, pv=moves("e1e2"))
    found = verify_fork(board, candidate, actual, evaluator)
    assert found is not None
    assert found.material_gain == 5
    assert found.gap == 500


def test_capturable_forking_knight_is_rejected():
    board = chess.Board("rb2k3/8/8/3N4/8/8/8/4K3 w - - 0 1")  # Bb8 can take on c7
    candidate = next(c for c in knight_fork_candidates(board) if c.move.uci() == "d5c7")
    evaluator = FakeEvaluator({(board.fen(), "d5c7"): MoveEval(cp=-300, mate=None, pv=moves("d5c7", "b8c7"))})
    assert verify_fork(board, candidate, MoveEval(0, None, []), evaluator) is None


def test_equally_good_actual_move_is_not_a_mistake():
    board = chess.Board(FORK_KING_ROOK)
    candidate = next(c for c in knight_fork_candidates(board) if c.move.uci() == "d5c7")
    evaluator = FakeEvaluator({(board.fen(), "d5c7"): MoveEval(cp=500, mate=None, pv=moves("d5c7", "e8d7", "c7a8"))})
    assert verify_fork(board, candidate, MoveEval(cp=450, mate=None, pv=[]), evaluator) is None


def test_illegal_engine_line_is_rejected():
    board = chess.Board(FORK_KING_ROOK)
    candidate = next(c for c in knight_fork_candidates(board) if c.move.uci() == "d5c7")
    # Pretend the engine sent garbage: after Nc7+ Black is in check, so ...Ra1 is not legal
    evaluator = FakeEvaluator({(board.fen(), "d5c7"): MoveEval(cp=500, mate=None, pv=moves("d5c7", "a8a1"))})
    assert verify_fork(board, candidate, MoveEval(0, None, []), evaluator) is None


def test_pipeline_records_one_finding_with_explanation():
    board = chess.Board(FORK_KING_ROOK)
    evaluator = FakeEvaluator({(board.fen(), "d5c7"): MoveEval(cp=500, mate=None, pv=moves("d5c7", "e8d7", "c7a8"))})
    result = analyze_game(FORK_KING_ROOK, ["e1e2", "e8d8"], "white", evaluator)
    assert result.complete and result.positions_analyzed == 1
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding["candidate_san"] == "Nc7+"
    assert finding["actual_san"] == "Ke2"
    assert "Nc7+" in finding["explanation"] and "rook on a8" in finding["explanation"]


def test_pipeline_stops_when_cancelled():
    result = analyze_game(FORK_KING_ROOK, ["e1e2", "e8d8"], "white", FakeEvaluator({}), should_continue=lambda d, t: False)
    assert result.complete is False

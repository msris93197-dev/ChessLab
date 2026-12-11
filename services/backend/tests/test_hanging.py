"""Hanging-piece detector: the 12 examples from docs/taxonomy.md (Part 2), plus filter tests.

Fast tests use a scripted evaluator with the engine lines and gaps recorded in the taxonomy
(Stockfish 15.1, depth 16), so they run in CI without Stockfish. The last test re-checks the
same 12 positions with the real engine when one is installed (for example inside the API container).
"""

import os
import shutil

import chess
import pytest

from app.analysis.engine import MoveEval
from app.analysis.hanging import detect_hanging, find_hanging, hanging_candidate


def san_moves(fen: str, sans: str) -> list[chess.Move]:
    board = chess.Board(fen)
    out = []
    for san in sans.split():
        move = board.parse_san(san)
        out.append(move)
        board.push(move)
    return out


class ScriptedEvaluator:
    """Plays back one recorded engine result: the played move's line and score, and the gap to the best move."""

    name = "scripted"
    limits = {"depth": 16}

    def __init__(self, fen: str, line: str, gap: int):
        self.pv = san_moves(fen, line)
        self.gap = gap
        self.calls = 0

    def eval_move(self, board: chess.Board, move: chess.Move) -> MoveEval:
        self.calls += 1
        return MoveEval(cp=-self.gap, mate=None, pv=self.pv if move == self.pv[0] else [move])

    def eval_best(self, board: chess.Board) -> MoveEval:
        self.calls += 1
        return MoveEval(cp=0, mate=None, pv=[])


# (id, FEN, engine line starting with the move played, gap in centipawns) from docs/taxonomy.md section 7
POSITIVE = [
    ("H1", "r2qk3/pp3ppp/4p3/8/8/8/PP3PPP/R2Q2K1 w - - 0 1", "Qd5 Qxd5 h4 Rd8 g4 Qd1+", 579, chess.QUEEN, 9),
    ("H2", "r3k3/ppq2ppp/4p3/8/8/2N5/PP3PPP/R2Q2K1 w - - 0 1", "Nd5 exd5 Qd3 Rd8 Qxh7 Qe5", 427, chess.KNIGHT, 2),
    ("H3", "3rk3/pp3ppp/8/8/8/8/PB3PPP/2R3K1 w - - 0 1", "Bd4 Rxd4 g3 Kd7 Rc3 a5", 747, chess.BISHOP, 3),
    ("H4", "3r2k1/5ppp/8/8/8/2N5/5PPP/6K1 b - - 0 1", "Rd5 Nxd5 Kf8 f4 Ke8 Kf2", 1131, chess.ROOK, 5),
    ("H5", "r3k3/pp3ppp/1b6/8/3N4/8/PP3PPP/3R2K1 w - - 0 1", "Rc1 Bxd4 g3 Rd8 Rc7 b5", 478, chess.KNIGHT, 3),
    ("H6", "4k3/pp1q1ppp/8/8/8/5P2/PP1Q1P1P/6K1 b - - 0 1", "Qg4+ fxg4 Ke7 Qd5 b5 Kg2", 987, chess.QUEEN, 9),
]

NEGATIVE = [
    ("N1", "r4rk1/pp3ppp/8/4q3/8/2P5/PP1Q1PPP/R4RK1 w - - 0 1", "Qd4 Qxd4 cxd4", 92),
    ("N2", "1r4k1/5ppp/8/8/8/8/3Q1PPP/3R2K1 w - - 0 1", "Qd8+ Rxd8 Rxd8#", 0),
    ("N3", "1q2k3/ppp2ppp/8/8/3P4/5N2/PPP2PPP/3Q2K1 w - - 0 1", "Ne5 Qd8 Qg4 c5", 23),
    ("N4", "6k1/6pp/8/8/1n6/8/5KPP/R7 w - - 0 1", "Ke3 Nc2+ Kd3 Nxa1", 786),
    ("N5", "4k3/pp3ppp/8/8/3n4/8/1P3PPP/5RK1 w - - 0 1", "b3 Nxb3 Rd1 Ke7", 306),
    ("N6", "3rk3/pp3ppp/8/8/8/8/PB3PPP/2R3K1 w - - 0 1", "Bxg7 Rd6 a4 Ra6", 1),
]


@pytest.mark.parametrize("ex", POSITIVE, ids=[p[0] for p in POSITIVE])
def test_positive_examples_are_reported(ex):
    _, fen, line, gap, piece_type, loss = ex
    board = chess.Board(fen)
    evaluator = ScriptedEvaluator(fen, line, gap)
    found = detect_hanging(board, evaluator.pv[0], evaluator)
    assert found is not None
    assert found.piece_type == piece_type
    assert found.material_loss == loss
    assert found.gap_cp == gap


@pytest.mark.parametrize("ex", NEGATIVE, ids=[n[0] for n in NEGATIVE])
def test_negative_examples_are_not_reported(ex):
    _, fen, line, gap = ex
    board = chess.Board(fen)
    evaluator = ScriptedEvaluator(fen, line, gap)
    assert detect_hanging(board, evaluator.pv[0], evaluator) is None


def test_hanging_queen_is_found():
    board = chess.Board("4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1")  # Qd4?? hangs to ...Qxd4
    actual = chess.Move.from_uci("d2d4")
    actual_eval = MoveEval(cp=-900, mate=None, pv=[actual, chess.Move.from_uci("d5d4"), chess.Move.from_uci("e1e2")])
    best_eval = MoveEval(cp=0, mate=None, pv=[chess.Move.from_uci("d2d5")])
    found = find_hanging(board, actual, actual_eval, best_eval)
    assert found is not None and found.material_loss == 9


def test_equal_exchange_is_not_hanging():
    board = chess.Board("4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1")
    actual = chess.Move.from_uci("d2d5")  # QxQ: a capture, not a blunder
    actual_eval = MoveEval(cp=0, mate=None, pv=[actual, chess.Move.from_uci("e8e7")])
    assert find_hanging(board, actual, actual_eval, MoveEval(cp=0, mate=None, pv=[actual])) is None


def test_illegal_engine_line_is_rejected():
    fen, line, gap = POSITIVE[2][1], POSITIVE[2][2], POSITIVE[2][3]
    board = chess.Board(fen)
    pv = san_moves(fen, line)[:2] + [chess.Move.from_uci("a1a8")]  # garbage third move
    assert find_hanging(board, pv[0], MoveEval(cp=-gap, mate=None, pv=pv), MoveEval(cp=0, mate=None, pv=[])) is None


# ---- the cheap filter: no engine call unless a piece worth >= 2 pawns can be won by a capture ----


def test_quiet_move_is_not_a_candidate():
    board = chess.Board("r2qk3/pp3ppp/4p3/8/8/8/PP3PPP/R2Q2K1 w - - 0 1")
    assert not hanging_candidate(board, board.parse_san("h3"))


def test_filter_skips_the_engine():
    fen = "r2qk3/pp3ppp/4p3/8/8/8/PP3PPP/R2Q2K1 w - - 0 1"
    evaluator = ScriptedEvaluator(fen, "Qd5 Qxd5", 579)
    assert detect_hanging(chess.Board(fen), chess.Board(fen).parse_san("h3"), evaluator) is None
    assert evaluator.calls == 0


def test_a_hanging_pawn_is_not_a_candidate():
    board = chess.Board("4k3/pp3ppp/8/8/3n4/8/1P3PPP/5RK1 w - - 0 1")  # b3 lets ...Nxb3 win only a pawn
    assert not hanging_candidate(board, board.parse_san("b3"))


def test_defended_piece_attacked_by_a_bigger_piece_is_not_a_candidate():
    board = chess.Board("1q2k3/ppp2ppp/8/8/3P4/5N2/PPP2PPP/3Q2K1 w - - 0 1")  # Ne5 is defended by d4
    assert not hanging_candidate(board, board.parse_san("Ne5"))


def test_moving_a_defender_away_is_a_candidate():
    board = chess.Board("r3k3/pp3ppp/1b6/8/3N4/8/PP3PPP/3R2K1 w - - 0 1")  # Rc1 leaves Nd4 to ...Bxd4
    assert hanging_candidate(board, board.parse_san("Rc1"))


# ---- optional: the same 12 examples against the real engine ----

STOCKFISH = os.environ.get("STOCKFISH_PATH", "/usr/games/stockfish")


@pytest.mark.skipif(shutil.which(STOCKFISH) is None, reason="Stockfish not installed (runs inside the API container)")
def test_examples_with_real_stockfish():
    from app.analysis.engine import StockfishEvaluator

    evaluator = StockfishEvaluator(STOCKFISH, threads=1, hash_mb=64, depth=16, time_s=15)
    try:
        for _, fen, line, *_ in POSITIVE:
            board = chess.Board(fen)
            assert detect_hanging(board, board.parse_san(line.split()[0]), evaluator) is not None, fen
        for _, fen, line, _ in NEGATIVE:
            board = chess.Board(fen)
            assert detect_hanging(board, board.parse_san(line.split()[0]), evaluator) is None, fen
    finally:
        evaluator.close()

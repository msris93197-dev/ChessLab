"""P16.09: pins and skewers (docs/taxonomy.md, Part 4). Geometry tests need no engine; the verification and the
mistake check use a scripted engine, so these run in CI without Stockfish."""

import chess

from app.analysis.detectors import Context, detect_all, pin_findings, skewer_findings
from app.analysis.engine import MoveEval
from app.analysis.mistakes import check_mistakes
from app.analysis.pins import line_candidates
from app.config import get_settings

ABSOLUTE_PIN = "4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1"  # Bb5 pins the knight on c6 to the king
RELATIVE_PIN = "3qk3/8/8/3n4/8/8/8/R3K3 w - - 0 1"  # Rd1 pins the knight on d5 to the queen
ROOK_SKEWER = "8/8/8/3k3r/8/8/8/R3K3 w - - 0 1"  # Ra5+ skewers the king and the rook on h5
BISHOP_SKEWER = "8/8/8/B1k5/7K/8/8/6r1 w - - 0 1"  # Bb6+ skewers the king and the rook on g1


class FakeEvaluator:
    name = "fake"
    limits = {"depth": 12}

    def __init__(self, scripted: dict):
        self.scripted = scripted

    def eval_move(self, board: chess.Board, move: chess.Move) -> MoveEval:
        return self.scripted.get((board.fen(), move.uci()), MoveEval(cp=0, mate=None, pv=[move]))

    def eval_best(self, board: chess.Board) -> MoveEval:
        return MoveEval(cp=0, mate=None, pv=[])


def line(fen: str, sans: str) -> list[chess.Move]:
    board, out = chess.Board(fen), []
    for san in sans.split():
        out.append(board.parse_san(san))
        board.push(out[-1])
    return out


def ideas(fen: str) -> set[tuple[str, str, str, str]]:
    board = chess.Board(fen)
    return {
        (board.san(c.move), c.kind, chess.piece_name(c.front.piece_type), chess.piece_name(c.back.piece_type))
        for c in line_candidates(board)
    }


# --- geometry -----------------------------------------------------------------------------------------------------


def test_absolute_pin():
    assert ("Bb5", "pin", "knight", "king") in ideas(ABSOLUTE_PIN)


def test_relative_pin():
    assert ("Rd1", "pin", "knight", "queen") in ideas(RELATIVE_PIN)


def test_rook_skewer():
    assert ideas(ROOK_SKEWER) == {("Ra5+", "skewer", "king", "rook")}


def test_bishop_skewer():
    assert ideas(BISHOP_SKEWER) == {("Bb6+", "skewer", "king", "rook")}


def test_equal_pieces_are_neither():
    assert ideas("8/8/8/3r3r/8/8/8/R3K1k1 w - - 0 1") == set()  # a rook in front of a rook


def test_pawns_never_count():
    assert ideas("4k3/8/2p5/8/8/8/8/4KB2 w - - 0 1") == set()  # Bb5 "pins" a pawn


def test_our_own_piece_blocks_the_line():
    assert ideas("4k3/8/2N5/8/8/8/8/4KB2 w - - 0 1") == set()


def test_a_checkmate_is_not_a_pin_or_skewer():
    # Qb1# also puts the king and the rook on h1 on one line, but it is a mate in one, not a skewer.
    found = ideas("4rrk1/R6p/3p2pb/1p3q2/2p5/2P2P2/1P3Q1P/3K1B1R b - - 1 27")
    assert not any(san == "Qb1#" for san, *_ in found)
    assert found == {("Re1+", "pin", "bishop", "rook"), ("Qxf3+", "skewer", "queen", "bishop")}


def test_knights_cannot_pin():
    assert ideas("4k3/8/2n5/8/8/8/8/4KN2 w - - 0 1") == set()


# --- verification and records -----------------------------------------------------------------------------------


def test_a_verified_pin_is_explained_from_the_evidence():
    engine = FakeEvaluator({(ABSOLUTE_PIN, "f1b5"): MoveEval(cp=320, mate=None, pv=line(ABSOLUTE_PIN, "Bb5 Kd8 Bxc6"))})
    board = chess.Board(ABSOLUTE_PIN)
    [finding] = pin_findings(Context(board, 0, chess.Move.from_uci("e1d2"), engine))
    assert finding["concept"] == "pin" and finding["candidate_san"] == "Bb5" and finding["material_gain"] == 3
    assert [t["role"] for t in finding["targets"]] == ["front", "back"]
    assert "the bishop move Bb5 was available. It pins the knight on c6 to the king on e8" in finding["explanation"]


def test_a_skewer_must_win_the_piece_behind():
    board = chess.Board(ROOK_SKEWER)
    won = FakeEvaluator({(ROOK_SKEWER, "a1a5"): MoveEval(cp=480, mate=None, pv=line(ROOK_SKEWER, "Ra5+ Ke4 Rxh5"))})
    [finding] = skewer_findings(Context(board, 0, chess.Move.from_uci("e1e2"), won))
    assert "the rook on h5 behind it is exposed" in finding["explanation"]
    nothing_won = FakeEvaluator({(ROOK_SKEWER, "a1a5"): MoveEval(cp=480, mate=None, pv=line(ROOK_SKEWER, "Ra5+ Ke4 Kd2"))})
    assert skewer_findings(Context(board, 0, chess.Move.from_uci("e1e2"), nothing_won)) == []


def test_a_small_gap_is_not_a_mistake():
    engine = FakeEvaluator({(ABSOLUTE_PIN, "f1b5"): MoveEval(cp=100, mate=None, pv=line(ABSOLUTE_PIN, "Bb5 Kd8 Bxc6"))})
    assert pin_findings(Context(chess.Board(ABSOLUTE_PIN), 0, chess.Move.from_uci("e1d2"), engine)) == []


def test_the_mistake_check_names_a_missed_pin():
    engine = FakeEvaluator({(ABSOLUTE_PIN, "f1b5"): MoveEval(cp=320, mate=None, pv=line(ABSOLUTE_PIN, "Bb5 Kd8 Bxc6"))})
    result = check_mistakes(ABSOLUTE_PIN, ["e1d2"], "white", {0: "blunder"}, engine)
    assert result.labels == {0: "pin"}


def test_a_switched_off_detector_reports_nothing(monkeypatch):
    engine = FakeEvaluator({(ABSOLUTE_PIN, "f1b5"): MoveEval(cp=320, mate=None, pv=line(ABSOLUTE_PIN, "Bb5 Kd8 Bxc6"))})
    ctx = Context(chess.Board(ABSOLUTE_PIN), 0, chess.Move.from_uci("e1d2"), engine)
    assert [f["concept"] for f in detect_all(ctx)] == ["pin"]
    monkeypatch.setattr(get_settings(), "disabled_detectors", "pin")  # P16.13: DISABLED_DETECTORS=pin
    assert detect_all(Context(chess.Board(ABSOLUTE_PIN), 0, chess.Move.from_uci("e1d2"), engine)) == []

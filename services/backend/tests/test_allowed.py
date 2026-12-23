"""P16.12: tactics your move ALLOWED (docs/taxonomy.md, Part 7). The missed direction of each concept is tested in
test_forks.py, test_pins.py, test_discovered.py and test_mates.py; these test the other direction. Scripted engines
only: the engine's line for the move played holds the opponent's best reply, and that is all the detector reads."""

import chess

from app.analysis.detectors import Context, allowed_findings
from app.analysis.engine import MATE_CP, MoveEval
from app.analysis.mistakes import check_mistakes
from app.config import get_settings

# The move played in each position hands the opponent the tactic.
FORK = ("4k3/8/8/8/1n6/8/8/R2QK3 w - - 0 1", "Qg4", "Qg4 Nc2+ Kd2 Nxa1")  # the queen stops guarding c2
# From a real game, checked with Stockfish: Black's king walks onto the a2-g8 diagonal and Bc4 pins the rook to it.
PIN = ("8/4k3/R4p2/pBPr1p1p/P6P/5P2/2b3P1/6K1 b - - 0 34", "Kf7", "Kf7 Bc4 Ke7 Bxd5")
SKEWER = ("r5k1/8/8/8/8/3K4/8/4Q3 w - - 0 1", "Ke3", "Ke3 Re8+ Kd2 Rxe1 Kxe1")  # the king steps in front of the queen
DISCOVERED = ("3r2k1/8/8/3n4/8/8/8/3Q3K w - - 0 1", "Kg2", "Kg2 Nf4+ Kf3 Rxd1 Kxf4")  # Nf4+ uncovers Rd8 on Qd1
SAFE = {FORK[0]: "Qd2", PIN[0]: "Rxc5", SKEWER[0]: "Kc3", DISCOVERED[0]: "Qd2"}  # what the engine preferred


class FakeEvaluator:
    """eval_move(position, move played) and eval_best(position) are scripted; anything else scores 0."""

    name = "fake"
    limits = {"depth": 12}

    def __init__(self, moves: dict, best: dict):
        self.moves, self.best = moves, best

    def eval_move(self, board: chess.Board, move: chess.Move) -> MoveEval:
        return self.moves.get((board.fen(), move.uci()), MoveEval(cp=0, mate=None, pv=[move]))

    def eval_best(self, board: chess.Board) -> MoveEval:
        return self.best.get(board.fen(), MoveEval(cp=0, mate=None, pv=[]))


def line(fen: str, sans: str) -> list[chess.Move]:
    board, out = chess.Board(fen), []
    for san in sans.split():
        out.append(board.parse_san(san))
        board.push(out[-1])
    return out


def engine_for(case: tuple[str, str, str], cp_played: int = -450, sans: str | None = None) -> FakeEvaluator:
    fen, played, played_line = case
    move = chess.Board(fen).parse_san(played)
    return FakeEvaluator(
        moves={(fen, move.uci()): MoveEval(cp=cp_played, mate=None, pv=line(fen, sans or played_line))},
        best={fen: MoveEval(cp=0, mate=None, pv=line(fen, SAFE[fen]))},
    )


def allowed(case: tuple[str, str, str], engine: FakeEvaluator) -> list[dict]:
    fen, played, _ = case
    board = chess.Board(fen)
    return allowed_findings(Context(board, 20, board.parse_san(played), engine))


# --- one test per concept -----------------------------------------------------------------------------------------


def test_your_move_allowed_a_fork():
    [finding] = allowed(FORK, engine_for(FORK))
    assert (finding["concept"], finding["kind"]) == ("fork", "allowed_tactic")
    assert (finding["actual_san"], finding["candidate_san"]) == ("Qg4", "Qd2")  # played, and what avoided it
    assert finding["line_san"] == ["Qg4", "Nc2+", "Kd2", "Nxa1"] and finding["material_gain"] == 5
    assert {t["piece"] for t in finding["targets"]} == {"king", "rook"}
    assert finding["explanation"].startswith(
        "On move 11 (White), your move Qg4 allowed a fork: the opponent's knight move Nc2+ aims at your"
    )
    assert "they win about 5 pawns of material. The engine preferred Qd2, which avoided it." in finding["explanation"]


def test_your_move_allowed_a_pin():
    [finding] = allowed(PIN, engine_for(PIN))
    assert finding["concept"] == "pin" and finding["material_gain"] == 5  # the rook
    assert finding["targets"] == [{"square": "d5", "piece": "rook"}]
    assert "your move Kf7 allowed a pin: the opponent's bishop move Bc4 aims at your rook on d5" in finding["explanation"]


def test_your_move_allowed_a_skewer():
    [finding] = allowed(SKEWER, engine_for(SKEWER))
    assert finding["concept"] == "skewer" and finding["targets"] == [{"square": "e1", "piece": "queen"}]
    assert "allowed a skewer: the opponent's rook move Re8+ aims at your queen on e1" in finding["explanation"]


def test_your_move_allowed_a_discovered_attack(monkeypatch):
    monkeypatch.setattr(get_settings(), "disabled_detectors", "")  # switched off by default since P16.13
    [finding] = allowed(DISCOVERED, engine_for(DISCOVERED))
    assert finding["concept"] == "discovered_attack" and finding["material_gain"] == 6
    assert "allowed a discovered attack: the opponent's knight move Nf4+" in finding["explanation"]


# --- what is not reported -----------------------------------------------------------------------------------------


def test_a_move_about_as_good_as_the_best_allowed_nothing():
    assert allowed(FORK, engine_for(FORK, cp_played=-100)) == []  # within 150 cp of the best move


def test_the_line_must_win_material():
    assert allowed(FORK, engine_for(FORK, sans="Qg4 Nc2+ Kd2 Na3")) == []  # the knight never takes the rook


def test_a_reply_that_is_not_a_tactic_is_not_reported():
    assert allowed(FORK, engine_for(FORK, sans="Qg4 Kf8 Qxb4+")) == []


def test_an_allowed_mate_in_2_is_left_to_the_mate_detector():
    fen, played, played_line = FORK
    move = chess.Board(fen).parse_san(played)
    engine = FakeEvaluator(
        moves={(fen, move.uci()): MoveEval(cp=-MATE_CP, mate=-2, pv=line(fen, played_line))},
        best={fen: MoveEval(cp=0, mate=None, pv=line(fen, "Qd2"))},
    )
    assert allowed(FORK, engine) == []


def test_the_mistake_check_names_an_allowed_tactic():
    fen, _, _ = FORK
    result = check_mistakes(fen, [line(fen, "Qg4")[0].uci()], "white", {0: "blunder"}, engine_for(FORK))
    assert result.labels == {0: "fork"}
    assert [(f["concept"], f["kind"]) for f in result.findings] == [("fork", "allowed_tactic")]

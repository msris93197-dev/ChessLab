"""P16.10: discovered attacks (docs/taxonomy.md, Part 5). Geometry tests need no engine; the verification and the
mistake check use a scripted engine, so these run in CI without Stockfish."""

import chess

from app.analysis.detectors import Context, discovered_findings
from app.analysis.discovered import discovered_candidates
from app.analysis.engine import MoveEval
from app.analysis.mistakes import check_mistakes
from app.config import get_settings

ROOK_BEHIND_KNIGHT = "3q2k1/5ppp/8/3N4/8/8/5PPP/3R2K1 w - - 0 1"  # Nf6+ / Ne7+: check, and Rd1 now attacks Qd8
CHECK_AND_CAPTURE = "4k3/8/8/2q5/4N3/8/8/4R1K1 w - - 0 1"  # Nxc5+: discovered check while the knight takes the queen
QUEEN_BEHIND_ROOK = "3k4/8/8/8/3R3n/8/8/3QK3 w - - 0 1"  # any rook move along rank 4: check from Qd1, Nh4 attacked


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


def ideas(fen: str) -> set[tuple[str, str, str]]:
    """(move, line piece, what the line piece now attacks) for every candidate."""
    board = chess.Board(fen)
    return {(board.san(c.move), c.line_piece, chess.piece_name(c.discovered.piece_type)) for c in discovered_candidates(board)}


# --- geometry -----------------------------------------------------------------------------------------------------


def test_the_knight_uncovers_the_rook_and_gives_check():
    assert ideas(ROOK_BEHIND_KNIGHT) == {("Nf6+", "rook", "queen"), ("Ne7+", "rook", "queen")}


def test_a_discovered_check_with_a_capture():
    assert ideas(CHECK_AND_CAPTURE) == {("Nxc5+", "rook", "king")}


def test_a_piece_that_stays_on_the_line_uncovers_nothing():
    # Rd2, Rd3 and Rd5 to Rd7 stay on the d-file; every rook move along rank 4 uncovers check and attacks the knight.
    found = {san for san, *_ in ideas(QUEEN_BEHIND_ROOK)}
    assert found == {"Ra4+", "Rb4+", "Rc4+", "Re4+", "Rf4+", "Rg4+", "Rxh4+"}


def test_a_single_threat_is_not_enough():
    # Every knight move uncovers check. Nd6+ and Nf6+ are even double check, but on the same king: nothing else is
    # attacked, so there is nothing to win and none of them is a candidate.
    assert ideas("4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1") == set()


def test_pawns_are_never_the_discovered_target():
    assert ideas("4k3/8/8/4p3/4N3/8/8/4R1K1 w - - 0 1") == set()


def test_a_checkmate_is_not_a_discovered_attack():
    # Every knight move is mate on the back rank (Nf7# is a double check): the mate concept, P16.11, reports it.
    assert ideas("R2N3k/6pp/8/8/8/8/8/6K1 w - - 0 1") == set()


def test_one_candidate_per_move():
    board = chess.Board(ROOK_BEHIND_KNIGHT)
    moves = [c.move for c in discovered_candidates(board)]
    assert len(moves) == len(set(moves))


# --- engine verification (scripted) -------------------------------------------------------------------------------

WINS_THE_QUEEN = MoveEval(cp=700, mate=None, pv=line(ROOK_BEHIND_KNIGHT, "Nf6+ gxf6 Rxd8+"))


def test_a_verified_discovered_attack_is_explained_from_the_evidence():
    engine = FakeEvaluator({(ROOK_BEHIND_KNIGHT, "d5f6"): WINS_THE_QUEEN})
    board = chess.Board(ROOK_BEHIND_KNIGHT)
    [finding] = discovered_findings(Context(board, 0, chess.Move.from_uci("g1f1"), engine))
    assert finding["concept"] == "discovered_attack" and finding["candidate_san"] == "Nf6+"
    assert finding["material_gain"] == 6  # the queen (9) for the knight (3)
    assert [t["role"] for t in finding["targets"]] == ["discovered", "second"]
    assert (
        "the knight move Nf6+ was available. It moves the knight out of the way of your rook on d1, which now attacks "
        "the queen on d8, while the knight itself attacks the king on g8." in finding["explanation"]
    )


def test_the_line_must_win_material():
    nothing = MoveEval(cp=700, mate=None, pv=line(ROOK_BEHIND_KNIGHT, "Nf6+ Kh8 Ng4"))
    engine = FakeEvaluator({(ROOK_BEHIND_KNIGHT, "d5f6"): nothing})
    assert discovered_findings(Context(chess.Board(ROOK_BEHIND_KNIGHT), 0, chess.Move.from_uci("g1f1"), engine)) == []


def test_the_capture_is_explained():
    wins = MoveEval(cp=900, mate=None, pv=line(CHECK_AND_CAPTURE, "Nxc5+ Kd8 Nb7+"))
    engine = FakeEvaluator({(CHECK_AND_CAPTURE, "e4c5"): wins})
    [finding] = discovered_findings(Context(chess.Board(CHECK_AND_CAPTURE), 0, chess.Move.from_uci("g1f1"), engine))
    assert "which now attacks the king on e8, while the knight itself takes the queen on c5." in finding["explanation"]
    assert finding["targets"][-1] == {"square": "c5", "piece": "queen", "role": "captured"}


def test_the_mistake_check_names_a_missed_discovered_attack(monkeypatch):
    monkeypatch.setattr(get_settings(), "disabled_detectors", "")  # switched off by default since P16.13
    engine = FakeEvaluator({(ROOK_BEHIND_KNIGHT, "d5f6"): WINS_THE_QUEEN})
    result = check_mistakes(ROOK_BEHIND_KNIGHT, ["g1f1"], "white", {0: "blunder"}, engine)
    assert result.labels == {0: "discovered_attack"}


def test_discovered_attacks_are_off_by_default():
    """P16.13: below the ADR 0007 bar (evaluation/RESULTS.md Part 4), so the default switches them off."""
    engine = FakeEvaluator({(ROOK_BEHIND_KNIGHT, "d5f6"): WINS_THE_QUEEN})
    result = check_mistakes(ROOK_BEHIND_KNIGHT, ["g1f1"], "white", {0: "blunder"}, engine)
    assert result.labels == {0: None}  # checked, no pattern identified

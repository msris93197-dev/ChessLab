"""P16.11: missed and allowed mates in 1 or 2, and back-rank mates (docs/taxonomy.md, Part 6). Scripted engines only,
so these run in CI without Stockfish: the proof the detector checks is the line, replayed to checkmate on the board."""

import chess
from sqlalchemy import select

from app.analysis.detectors import Context, mate_findings
from app.analysis.engine import MATE_CP, MoveEval
from app.analysis.mates import is_back_rank_mate
from app.analysis.mistakes import check_mistakes, mate_plies, pick_mistakes
from app.db import SessionLocal
from app.jobs import handlers
from app.models import MoveEval as MoveEvalRow
from app.models import TacticalEvidence
from tests.test_mistakes import run_jobs

BACK_RANK = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"  # Ra8# : the black king is shut in by its own pawns
OPEN_KING = "k7/8/1K6/8/8/8/8/7R w - - 0 1"  # Rh8# : mate on the back rank, but not shut in by its own pieces
MATE_IN_2 = "k7/8/2K5/8/8/8/8/7R w - - 0 1"  # Kb6 Kb8 Rh8#
ALLOWS_BACK_RANK = "r5k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"  # Rd7?? Ra1+ Rd1 Rxd1# ; h3 was safe


class FakeEvaluator:
    """eval_best: {fen: MoveEval}; eval_move: {(fen, uci): MoveEval}. Anything else: 0 with a one-move line."""

    name = "fake"
    limits = {"depth": 12}

    def __init__(self, best: dict | None = None, moves: dict | None = None):
        self.best, self.moves = best or {}, moves or {}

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


def mate(n: int, fen: str, sans: str) -> MoveEval:
    """A score of mate in n (negative: being mated) with this line."""
    return MoveEval(cp=MATE_CP if n > 0 else -MATE_CP, mate=n, pv=line(fen, sans))


def findings(fen: str, played: str, engine: FakeEvaluator) -> list[dict]:
    board = chess.Board(fen)
    return mate_findings(Context(board, 0, board.parse_san(played), engine))


# --- missed mates -------------------------------------------------------------------------------------------------


def test_a_missed_back_rank_mate():
    engine = FakeEvaluator(best={BACK_RANK: mate(1, BACK_RANK, "Ra8#")})
    [finding] = findings(BACK_RANK, "h3", engine)
    assert (finding["concept"], finding["kind"]) == ("back_rank_mate", "missed_opportunity")
    assert finding["candidate_san"] == "Ra8#" and finding["line_san"] == ["Ra8#"]
    assert finding["targets"] == [{"square": "g8", "piece": "king", "role": "mated"}]
    assert finding["explanation"].startswith("On move 1 (White), you had a forced checkmate in 1 move: Ra8#. You played h3")
    assert "It is a back-rank mate: the king is shut in by its own pieces" in finding["explanation"]


def test_a_mate_on_the_back_rank_without_own_pieces_is_a_plain_mate():
    engine = FakeEvaluator(best={OPEN_KING: mate(1, OPEN_KING, "Rh8#")})
    [finding] = findings(OPEN_KING, "Rh2", engine)
    assert finding["concept"] == "mate"


def test_a_missed_mate_in_2():
    engine = FakeEvaluator(best={MATE_IN_2: mate(2, MATE_IN_2, "Kb6 Kb8 Rh8#")})
    [finding] = findings(MATE_IN_2, "Rh2", engine)
    assert finding["concept"] == "mate" and finding["line_san"] == ["Kb6", "Kb8", "Rh8#"]
    assert "forced checkmate in 2 moves: Kb6 Kb8 Rh8#" in finding["explanation"]


def test_a_slower_mate_is_not_a_miss():
    played = mate(3, MATE_IN_2, "Rh7 Kb8 Kb6 Ka8 Rh8#")  # the move played still mates by force
    engine = FakeEvaluator(best={MATE_IN_2: mate(2, MATE_IN_2, "Kb6 Kb8 Rh8#")}, moves={(MATE_IN_2, "h1h7"): played})
    assert findings(MATE_IN_2, "Rh7", engine) == []


def test_a_line_that_does_not_end_in_mate_is_not_stored():
    engine = FakeEvaluator(best={MATE_IN_2: mate(2, MATE_IN_2, "Kb6 Kb8 Rh7")})  # bad engine data: no checkmate
    assert findings(MATE_IN_2, "Rh2", engine) == []


def test_mates_longer_than_2_are_not_reported():
    engine = FakeEvaluator(best={MATE_IN_2: MoveEval(cp=MATE_CP, mate=3, pv=line(MATE_IN_2, "Kb6"))})
    assert findings(MATE_IN_2, "Rh2", engine) == []


# --- allowed mates ------------------------------------------------------------------------------------------------


def test_an_allowed_back_rank_mate():
    engine = FakeEvaluator(
        best={ALLOWS_BACK_RANK: MoveEval(cp=0, mate=None, pv=line(ALLOWS_BACK_RANK, "h3"))},
        moves={(ALLOWS_BACK_RANK, "d1d7"): mate(-2, ALLOWS_BACK_RANK, "Rd7 Ra1+ Rd1 Rxd1#")},
    )
    [finding] = findings(ALLOWS_BACK_RANK, "Rd7", engine)
    assert (finding["concept"], finding["kind"]) == ("back_rank_mate", "allowed_tactic")
    assert finding["candidate_san"] == "h3" and finding["line_san"] == ["Rd7", "Ra1+", "Rd1", "Rxd1#"]
    assert finding["targets"] == [{"square": "g1", "piece": "king", "role": "mated"}]
    assert "your move Rd7 allowed checkmate in 2 moves: Ra1+ Rd1 Rxd1#. A different move would have" in finding["explanation"]
    assert "your king is shut in" in finding["explanation"]


def test_a_lost_position_does_not_count_as_allowing_mate():
    engine = FakeEvaluator(
        best={ALLOWS_BACK_RANK: mate(-2, ALLOWS_BACK_RANK, "Rd7 Ra1+ Rd1 Rxd1#")},  # pretend every move gets mated
        moves={(ALLOWS_BACK_RANK, "d1d7"): mate(-2, ALLOWS_BACK_RANK, "Rd7 Ra1+ Rd1 Rxd1#")},
    )
    assert findings(ALLOWS_BACK_RANK, "Rd7", engine) == []


def test_back_rank_geometry():
    board = chess.Board(BACK_RANK)
    board.push_san("Ra8#")
    assert is_back_rank_mate(board)
    board = chess.Board(OPEN_KING)
    board.push_san("Rh8#")
    assert not is_back_rank_mate(board)


# --- which moves are checked --------------------------------------------------------------------------------------


def test_mate_plies_from_the_browser_scores():
    # (mate_before, mate_after) from White's view. White moves on even plies.
    scores = {
        0: (None, None),  # no mate anywhere
        1: (None, 1),  # Black's move allows White a mate in 1: allowed (Black)
        2: (1, None),  # White had mate in 1 and played something else: missed
        3: (None, None),
        4: (2, 3),  # White still mates, only more slowly: not a miss
        5: (-3, -2),  # Black was already being mated: not allowed by this move
        6: (2, 0),  # White mated: fine
        7: (None, 4),  # allows a mate in 4: longer than MAX_MATE
    }
    assert mate_plies(scores, white_starts=True) == {1, 2}


def test_mate_plies_come_before_blunders_whatever_their_class():
    classes = {0: "blunder", 2: "inaccuracy", 4: "mistake"}
    assert pick_mistakes(classes, {0, 2, 4}, max_checked=2, mate_plies={2}) == ([0, 2], [4])


def test_the_mistake_check_names_a_missed_mate():
    engine = FakeEvaluator(best={BACK_RANK: mate(1, BACK_RANK, "Ra8#")})
    result = check_mistakes(BACK_RANK, ["h2h3"], "white", {0: "inaccuracy"}, engine, mates={0})
    assert result.labels == {0: "back_rank_mate"}


# --- the job, end to end ------------------------------------------------------------------------------------------

# 1. e4 f6 2. d4 g5 3. Nc3?, missing 3. Qh5#. White (the player) is still winning (+90), so 3. Nc3 is only an
# inaccuracy (inaccuracies are not checked), yet it is checked because the browser saw the mate in 1.
GAME = '[White "me"]\n[Black "Stockfish"]\n[Result "*"]\n\n1. e4 f6 2. d4 g5 3. Nc3 e5 *\n'
SCORES = [{"cp": 30}, {"cp": 25}, {"cp": 60}, {"cp": 60}, {"mate": 1}, {"cp": 9000}, {"cp": 9000}]
BEST = ["e2e4", "e7e5", "d2d4", "e7e5", "d1h5", "e7e5"]
SCORED = {
    "engine": "stockfish.js 19.0.1 lite",
    "search_limit": {"depth": 14},
    "plies": [{"ply": i, "before": SCORES[i], "after": SCORES[i + 1], "best_uci": BEST[i]} for i in range(6)],
}
AFTER_G5 = "rnbqkbnr/ppppp2p/5p2/6p1/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 3"


def test_the_job_checks_a_missed_mate_even_as_an_inaccuracy(client, auth, monkeypatch):
    engine = FakeEvaluator(best={AFTER_G5: mate(1, AFTER_G5, "Qh5#")})
    monkeypatch.setattr(handlers, "evaluator", lambda: engine)
    headers = auth()
    game_id = client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=headers).json()["game_id"]
    run_jobs("none")  # drop the game's own analyze_game job
    data = client.put(f"/v1/games/{game_id}/move-evals", json=SCORED, headers=headers).json()
    assert data["plies"][4]["class"] == "inaccuracy" and data["coverage"]["mistakes"] == 0

    assert run_jobs("check_mistakes") == [{"checked": 1, "named": 1, "skipped": 0, "findings": 1}]
    with SessionLocal() as db:
        assert db.scalar(select(MoveEvalRow.tactic).where(MoveEvalRow.ply == 4)) == "mate"
        [row] = db.scalars(select(TacticalEvidence))
        assert (row.ply, row.concept, row.kind, row.candidate_san) == (4, "mate", "missed_opportunity", "Qh5#")
    review = client.get(f"/v1/games/{game_id}/review", headers=headers).json()
    assert [(f["concept"], f["kind"]) for f in review["findings"]] == [("mate", "missed_opportunity")]

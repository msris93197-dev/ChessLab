"""P16.05: naming the tactic behind each mistake (ADR 0007). Scripted engines only, so these run in CI without
Stockfish. The real detectors are tested in test_forks.py and test_hanging.py; here we test what is new: which moves
are checked, how a label is chosen, and that the job stores labels and evidence without touching the scan's rows."""

import chess
import pytest
from sqlalchemy import select

from app.analysis import detectors
from app.analysis.engine import MoveEval as EngineEval
from app.analysis.mistakes import check_mistakes, pick_mistakes
from app.db import SessionLocal
from app.jobs import handlers, queue
from app.models import Job, MoveEval, TacticalEvidence

FORK_KING_ROOK = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"  # White to move: Nc7+ forks Ke8 and Ra8


class FakeEvaluator:
    """Scripted engine: {(fen, uci): EngineEval}. Anything else scores 0 with a one-move line."""

    name = "fake"
    limits = {"depth": 12}

    def __init__(self, scripted: dict | None = None):
        self.scripted = scripted or {}

    def eval_move(self, board: chess.Board, move: chess.Move) -> EngineEval:
        return self.scripted.get((board.fen(), move.uci()), EngineEval(cp=0, mate=None, pv=[move]))

    def eval_best(self, board: chess.Board) -> EngineEval:
        return EngineEval(cp=0, mate=None, pv=[])


def fork_engine() -> FakeEvaluator:
    line = [chess.Move.from_uci(u) for u in ("d5c7", "e8d7", "c7a8")]
    return FakeEvaluator({(FORK_KING_ROOK, "d5c7"): EngineEval(cp=500, mate=None, pv=line)})


# --- which moves are checked ---------------------------------------------------------------------------------------


def test_blunders_come_first_then_game_order():
    classes = {0: "mistake", 1: "blunder", 2: "blunder", 4: "inaccuracy", 6: "mistake", 8: None}
    to_check, skipped = pick_mistakes(classes, player_plies={0, 2, 4, 6, 8}, max_checked=2)
    assert to_check == [0, 2]  # the blunder on ply 2, then the earliest mistake
    assert skipped == [6]  # ply 1 is the opponent's; inaccuracies are never checked


# --- labels ----------------------------------------------------------------------------------------------------------


def test_a_missed_fork_names_the_mistake():
    result = check_mistakes(FORK_KING_ROOK, ["e1e2", "e8d8"], "white", {0: "blunder", 1: None}, fork_engine())
    assert result.labels == {0: "fork"}
    assert [f["concept"] for f in result.findings] == ["fork"]
    assert result.findings[0]["candidate_san"] == "Nc7+"


def test_no_verified_pattern_leaves_the_mistake_unnamed():
    result = check_mistakes(FORK_KING_ROOK, ["e1e2", "e8d8"], "white", {0: "mistake"}, FakeEvaluator())
    assert result.labels == {0: None} and result.findings == []


def test_the_opponents_mistakes_are_not_checked():
    result = check_mistakes(FORK_KING_ROOK, ["e1e2", "e8d8"], "white", {1: "blunder"}, fork_engine())
    assert result.labels == {}


def test_the_first_detector_in_order_names_the_mistake():
    found = lambda concept: lambda ctx: [{"concept": concept}]  # noqa: E731
    order = {"first": lambda ctx: [], "second": found("second"), "third": found("third")}
    result = check_mistakes(FORK_KING_ROOK, ["e1e2"], "white", {0: "blunder"}, FakeEvaluator(), detectors=order)
    assert result.labels == {0: "second"}
    assert [f["concept"] for f in result.findings] == ["second", "third"]  # every finding is kept as evidence


def test_cancelling_stops_before_the_next_mistake():
    result = check_mistakes(
        FORK_KING_ROOK, ["e1e2"], "white", {0: "blunder"}, fork_engine(), should_continue=lambda done, total: False
    )
    assert result.labels == {}


# --- the job ---------------------------------------------------------------------------------------------------------

# 1. e4 f6 2. d4?? g5?? 3. Qh5#. The scores make 2. d4 a blunder for White (the player), so the job has work to do.
GAME = '[White "me"]\n[Black "Stockfish"]\n[Result "1-0"]\n\n1. e4 f6 2. d4 g5 3. Qh5# 1-0\n'
SCORES = [{"cp": 30}, {"cp": 25}, {"cp": 60}, {"cp": -400}, {"mate": 1}, {"mate": 0}]
BEST = ["e2e4", "e7e5", "d2d4", "e7e5", "d1h5"]
SCORED = {
    "engine": "stockfish.js 19.0.1 lite",
    "search_limit": {"depth": 14},
    "plies": [{"ply": i, "before": SCORES[i], "after": SCORES[i + 1], "best_uci": BEST[i]} for i in range(5)],
}


def evidence(ply: int, concept: str) -> dict:
    """A complete tactical_evidence record, as a detector returns it."""
    return {
        "ply": ply, "concept": concept, "kind": "missed_opportunity", "fen_before": chess.STARTING_FEN,
        "actual_uci": "d2d4", "actual_san": "d4", "candidate_uci": "g1f3", "candidate_san": "Nf3", "targets": [],
        "line_uci": ["g1f3"], "line_san": ["Nf3"], "cp_actual": -400, "cp_candidate": 60, "mate_candidate": None,
        "material_gain": 3, "engine_limits": {"depth": 12}, "explanation_version": "test", "explanation": "test",
    }  # fmt: skip


def run_jobs(kind: str) -> list[dict]:
    """No worker in tests: claim the queued jobs and run the ones of this kind by hand."""
    results = []
    while (job := queue.claim()) is not None:
        if job.kind == kind:
            result = handlers.HANDLERS[kind](job)
            queue.complete(job, result)
            # P16.16: every result records the engine time; it varies, so check it and leave it out of comparisons.
            if "checked" in result or "analysis_run_id" in result:
                assert result.pop("seconds") >= 0
            results.append(result)
        else:
            queue.complete(job, {"skipped": "not under test"})
    return results


@pytest.fixture
def scored_game(client, auth, monkeypatch):
    monkeypatch.setattr(handlers, "evaluator", lambda: FakeEvaluator())
    headers = auth()
    game_id = client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=headers).json()["game_id"]
    run_jobs("none")  # drop the game's own analyze_game job: these tests queue what they need
    response = client.put(f"/v1/games/{game_id}/move-evals", json=SCORED, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["coverage"] == {"mistakes": 1, "checked": 0, "named": 0}
    return game_id, headers


def test_saving_scores_queues_the_mistake_check(scored_game):
    with SessionLocal() as db:
        kinds = [k for (k,) in db.execute(select(Job.kind).where(Job.status == "queued"))]
    assert kinds == ["check_mistakes"]


def test_the_job_labels_the_mistake_and_stores_the_evidence(client, scored_game, monkeypatch):
    monkeypatch.setitem(detectors.DETECTORS, "test_tactic", lambda ctx: [evidence(ctx.ply, "test_tactic")])
    assert run_jobs("check_mistakes") == [{"checked": 1, "named": 1, "skipped": 0, "findings": 1}]
    game_id, headers = scored_game
    data = client.get(f"/v1/games/{game_id}/move-evals", headers=headers).json()
    assert data["coverage"] == {"mistakes": 1, "checked": 1, "named": 1}
    assert data["plies"][2]["checked"] is True and data["plies"][2]["tactic"] == "test_tactic"
    assert data["plies"][3]["checked"] is False  # 2...g5?? is the opponent's blunder
    with SessionLocal() as db:
        assert [(e.ply, e.concept, e.origin) for e in db.scalars(select(TacticalEvidence))] == [(2, "test_tactic", "mistake")]


def test_an_unnamed_mistake_is_still_marked_checked(client, scored_game):
    assert run_jobs("check_mistakes") == [{"checked": 1, "named": 0, "skipped": 0, "findings": 0}]
    game_id, headers = scored_game
    data = client.get(f"/v1/games/{game_id}/move-evals", headers=headers).json()
    assert data["coverage"] == {"mistakes": 1, "checked": 1, "named": 0}
    assert data["plies"][2]["tactic"] is None


def test_the_whole_game_scan_keeps_the_mistake_evidence(scored_game, monkeypatch):
    monkeypatch.setitem(detectors.DETECTORS, "test_tactic", lambda ctx: [evidence(ctx.ply, "test_tactic")])
    run_jobs("check_mistakes")
    game_id, _ = scored_game
    monkeypatch.setattr(handlers, "heartbeat", lambda job, progress: False)  # this job is not in the queue table
    scan = queue.ClaimedJob(id=0, kind="analyze_game", payload={"game_id": game_id}, attempts=1, max_attempts=3, owner_id=None)
    assert handlers.handle_analyze_game(scan)["findings"] == 0  # the scan runs after the check and finds nothing
    with SessionLocal() as db:
        assert [e.origin for e in db.scalars(select(TacticalEvidence))] == ["mistake"]


def test_mistakes_over_the_budget_are_marked_checked(client, scored_game, monkeypatch):
    monkeypatch.setattr(handlers.get_settings(), "max_mistakes_checked", 0)
    assert run_jobs("check_mistakes") == [{"checked": 0, "named": 0, "skipped": 1, "findings": 0}]
    game_id, headers = scored_game
    data = client.get(f"/v1/games/{game_id}/move-evals", headers=headers).json()
    assert data["coverage"] == {"mistakes": 1, "checked": 1, "named": 0}  # the review stops waiting


def test_new_scores_clear_the_old_labels(client, scored_game, monkeypatch):
    monkeypatch.setitem(detectors.DETECTORS, "test_tactic", lambda ctx: [evidence(ctx.ply, "test_tactic")])
    run_jobs("check_mistakes")
    game_id, headers = scored_game
    data = client.put(f"/v1/games/{game_id}/move-evals", json=SCORED, headers=headers).json()
    assert data["coverage"] == {"mistakes": 1, "checked": 0, "named": 0}  # checked again by the new job
    with SessionLocal() as db:
        assert db.scalar(select(MoveEval.tactic).where(MoveEval.ply == 2)) is None


def test_background_uploads_queue_the_check_at_import_priority(client, scored_game):
    game_id, headers = scored_game
    run_jobs("none")  # empty the queue
    assert client.put(f"/v1/games/{game_id}/move-evals?background=true", json=SCORED, headers=headers).status_code == 200
    with SessionLocal() as db:
        assert db.execute(select(Job.kind, Job.priority).where(Job.status == "queued")).all() == [("check_mistakes", 0)]

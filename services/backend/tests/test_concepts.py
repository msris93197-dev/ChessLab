"""P16.14: every concept the review can name can be practised, has a hint and a Progress row, and blind assessment
draws from all of them."""

import sys
from pathlib import Path

import chess
from sqlalchemy import select

from app.db import SessionLocal
from app.learning.selector import CONCEPT_LABELS, CONCEPTS
from app.models import PracticeSession, Puzzle
from app.practice.grading import CONCEPT_HINTS

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "evaluation"))
from prepare_puzzles import concept_of  # noqa: E402

# A one-move mate: White plays Ra8# against the king on g8 behind its own pawns (setup move: Black's ...Kh8-g8).
BACK_RANK = {"source_fen": "7k/5ppp/8/8/8/8/5PPP/R5K1 b - - 0 1", "setup_uci": "h8g8",
             "playable_fen": "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 1 2", "solution_uci": ["a1a8"]}  # fmt: skip


def add_puzzle(puzzle_id: str, concept: str, pool: str) -> None:
    with SessionLocal() as db:
        db.add(
            Puzzle(
                id=puzzle_id,
                **BACK_RANK,
                rating=1200,
                rating_deviation=75,
                popularity=95,
                nb_plays=1000,
                themes=["mateIn1", "backRankMate"],
                concept=concept,
                pool=pool,
                game_url="https://lichess.org/test",
                dataset_version="test",
            )
        )
        db.commit()


def test_every_concept_has_a_label_and_a_hint():
    assert set(CONCEPT_LABELS) == set(CONCEPTS) and set(CONCEPT_HINTS) == set(CONCEPTS)
    assert set(CONCEPTS) >= {"fork", "pin", "skewer", "discovered_attack", "mate", "back_rank_mate", "hanging_piece"}


def test_the_concept_list_and_progress_cover_every_concept(client, auth):
    headers = auth()
    listed = [c["concept"] for c in client.get("/v1/practice/concepts").json()]
    assert listed == list(CONCEPTS)
    progress = client.get("/v1/progress", headers=headers).json()
    assert [c["concept"] for c in progress["concepts"]] == list(CONCEPTS)


def test_a_new_concept_can_be_practised(client, auth):
    add_puzzle("TEST_BRM", "back_rank_mate", "practice")
    headers = auth()
    started = client.post("/v1/practice/sessions", json={"concept": "back_rank_mate"}, headers=headers)
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    hint = client.post(f"/v1/practice/sessions/{session_id}/hint", headers=headers).json()
    assert hint["text"] == CONCEPT_HINTS["back_rank_mate"]
    solved = client.post(f"/v1/practice/sessions/{session_id}/moves", json={"uci": "a1a8"}, headers=headers).json()
    assert solved["outcome"] == "solved"


def test_an_unknown_concept_is_refused(client, auth):
    response = client.post("/v1/practice/sessions", json={"concept": "knight_fork"}, headers=auth())
    assert response.status_code == 422


def test_blind_assessment_spreads_over_the_concepts(client, auth):
    for i, concept in enumerate(["mate", "mate", "back_rank_mate", "back_rank_mate"]):
        add_puzzle(f"TEST_A{i}", concept, "assessment")
    headers = auth()
    for _ in range(2):
        started = client.post("/v1/practice/sessions", json={"mode": "assessment"}, headers=headers)
        assert started.status_code == 201, started.text
        assert started.json()["concept"] is None  # still hidden from the player
    with SessionLocal() as db:
        concepts = sorted(db.scalars(select(PracticeSession.concept).where(PracticeSession.mode == "assessment")))
    assert concepts == ["back_rank_mate", "mate"]  # the second test went to the concept not yet tested


def test_lichess_themes_map_to_concepts():
    board, move = chess.Board(), chess.Move.from_uci("e2e4")
    assert concept_of(board, move, {"mateIn2", "backRankMate"}) == "back_rank_mate"
    assert concept_of(board, move, {"mateIn1", "fork"}) == "mate"  # mates first
    assert concept_of(board, move, {"mateIn3", "backRankMate"}) is None  # longer mates are not a concept here
    assert concept_of(board, move, {"discoveredAttack", "middlegame"}) == "discovered_attack"
    assert concept_of(board, move, {"pin", "skewer"}) == "pin"  # theme order decides
    assert concept_of(board, move, {"skewer"}) == "skewer"
    assert concept_of(board, move, {"hangingPiece"}) == "hanging_piece"
    assert concept_of(board, move, {"endgame"}) is None

import uuid
from datetime import datetime, timezone
from typing import Literal

import chess
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.learning import elo
from app.learning.selector import CONCEPT_LABELS, CONCEPTS, assessment_concept, choose, concept_rating
from app.models import PracticeEvent, PracticeSession, Puzzle, TacticalEvidence, Visitor
from app.practice.grading import IllegalMove, board_at, grade_move, hint_for
from app.security import current_visitor

router = APIRouter(prefix="/v1/practice", tags=["practice"])
MAX_HINT_LEVEL = 3


class StartIn(BaseModel):
    concept: Literal[CONCEPTS] | None = None  # P16.14: every concept in selector.CONCEPTS
    evidence_id: uuid.UUID | None = None  # "Practice this idea" from a review finding
    mode: Literal["practice", "assessment"] = "practice"


class SessionOut(BaseModel):
    session_id: uuid.UUID
    fen: str
    solver_color: str
    concept: str | None  # hidden in assessment mode: labelled practice and blind tests measure different things
    mode: str
    state: str
    puzzle_rating: int
    predicted_p: float
    last_move_uci: str  # the opponent's setup move, so the UI can highlight it


class MoveIn(BaseModel):
    uci: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")


class MoveOut(BaseModel):
    outcome: str  # correct | incorrect | solved
    fen: str
    opponent_reply_uci: str | None
    state: str
    first_try_success: bool | None
    rating_after: float | None


class HintOut(BaseModel):
    level: int
    text: str


class ConceptOut(BaseModel):
    concept: str
    label: str
    prompt: str


@router.get("/concepts", response_model=list[ConceptOut])
def list_concepts() -> list[ConceptOut]:
    return [
        ConceptOut(concept=concept, label=CONCEPT_LABELS[concept][0], prompt=CONCEPT_LABELS[concept][1]) for concept in CONCEPTS
    ]


def _owned(db: Session, session_id: uuid.UUID, visitor: Visitor) -> PracticeSession:
    s = db.get(PracticeSession, session_id)
    if s is None or s.owner_id != visitor.id:
        raise ApiError(404, "SESSION_NOT_FOUND", "Practice session not found.")
    return s


def _session_out(s: PracticeSession, p: Puzzle) -> SessionOut:
    board = board_at(p.playable_fen, p.solution_uci, s.progress_index)
    solver = chess.Board(p.playable_fen).turn
    return SessionOut(
        session_id=s.id,
        fen=board.fen(),
        solver_color="white" if solver else "black",
        concept=None if s.mode == "assessment" else s.concept,
        mode=s.mode,
        state=s.state,
        puzzle_rating=p.rating,
        predicted_p=round(s.predicted_p, 3),
        last_move_uci=p.setup_uci,
    )


@router.post("/sessions", response_model=SessionOut, status_code=201)
def start(body: StartIn, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> SessionOut:
    concept = body.concept or CONCEPTS[0]
    if body.mode == "assessment" and body.concept is None and body.evidence_id is None:
        concept = assessment_concept(db, visitor.id)  # P16.14: blind tests cover every concept
    if body.evidence_id is not None:
        evidence = db.get(TacticalEvidence, body.evidence_id)
        if evidence is None:
            raise ApiError(404, "EVIDENCE_NOT_FOUND", "Finding not found.")
        concept = evidence.concept
    sel = choose(db, visitor.id, concept, body.mode)
    s = PracticeSession(
        owner_id=visitor.id,
        puzzle_id=sel.puzzle.id,
        concept=concept,
        mode=body.mode,
        source_evidence_id=body.evidence_id,
        rating_before=sel.rating_before,
        predicted_p=sel.predicted_p,
        selection_reason=sel.reason,
        model_version=elo.MODEL_VERSION,
        exposure_count=sel.exposure_count,
    )
    db.add(s)
    db.commit()
    return _session_out(s, sel.puzzle)


@router.get("/sessions/{session_id}", response_model=SessionOut)
def read(session_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> SessionOut:
    s = _owned(db, session_id, visitor)
    return _session_out(s, db.get(Puzzle, s.puzzle_id))


def _finish(db: Session, s: PracticeSession, puzzle: Puzzle, solved: bool) -> float | None:
    """Applies the rating update exactly once, even if two requests race (guarded UPDATE)."""
    s.state = "solved" if solved else "failed"
    s.finished_at = datetime.now(timezone.utc)
    s.first_try_success = solved and s.mistakes == 0 and s.hints_used == 0
    claimed = db.execute(
        update(PracticeSession)
        .where(PracticeSession.id == s.id, PracticeSession.rating_applied.is_(False))
        .values(rating_applied=True)
    ).rowcount
    if claimed != 1:
        return None
    if s.mode == "assessment":
        return None
    rating = concept_rating(db, s.owner_id, s.concept, lock=True)
    rating.rating = elo.updated_rating(rating.rating, rating.attempts, puzzle.rating, bool(s.first_try_success))
    rating.attempts += 1
    return rating.rating


@router.post("/sessions/{session_id}/moves", response_model=MoveOut)
def submit_move(
    session_id: uuid.UUID, body: MoveIn, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)
) -> MoveOut:
    s = _owned(db, session_id, visitor)
    if s.state != "active":
        raise ApiError(409, "SESSION_FINISHED", "This exercise is already finished.")
    puzzle = db.get(Puzzle, s.puzzle_id)
    try:
        result = grade_move(puzzle.playable_fen, puzzle.solution_uci, s.progress_index, body.uci)
    except IllegalMove as exc:
        raise ApiError(422, "ILLEGAL_MOVE", "That move is not legal in this position.") from exc
    db.add(PracticeEvent(session_id=s.id, kind="move", uci=body.uci, correct=result.outcome != "incorrect"))
    rating_after = None
    if result.outcome == "incorrect":
        s.mistakes += 1
    else:
        s.progress_index = result.next_index
        if result.outcome == "solved":
            rating_after = _finish(db, s, puzzle, solved=True)
    db.commit()
    return MoveOut(
        outcome=result.outcome,
        fen=result.fen,
        opponent_reply_uci=result.opponent_reply,
        state=s.state,
        first_try_success=s.first_try_success,
        rating_after=rating_after,
    )


@router.post("/sessions/{session_id}/hint", response_model=HintOut)
def hint(session_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> HintOut:
    s = _owned(db, session_id, visitor)
    if s.state != "active":
        raise ApiError(409, "SESSION_FINISHED", "This exercise is already finished.")
    if s.mode == "assessment":
        # Even the first hint names the concept, which would turn a blind test into labelled practice.
        raise ApiError(409, "NO_HINTS_IN_ASSESSMENT", "Hints are not available in a blind test.")
    puzzle = db.get(Puzzle, s.puzzle_id)
    level = min(s.hints_used + 1, MAX_HINT_LEVEL)
    s.hints_used = level
    db.add(PracticeEvent(session_id=s.id, kind="hint", hint_level=level))
    db.commit()
    return HintOut(level=level, text=hint_for(puzzle.playable_fen, puzzle.solution_uci, s.progress_index, level, s.concept))


@router.post("/sessions/{session_id}/give-up", response_model=MoveOut)
def give_up(session_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> MoveOut:
    s = _owned(db, session_id, visitor)
    if s.state != "active":
        raise ApiError(409, "SESSION_FINISHED", "This exercise is already finished.")
    puzzle = db.get(Puzzle, s.puzzle_id)
    rating_after = _finish(db, s, puzzle, solved=False)
    final = board_at(puzzle.playable_fen, puzzle.solution_uci, len(puzzle.solution_uci))
    db.commit()
    return MoveOut(
        outcome="incorrect",
        fen=final.fen(),
        opponent_reply_uci=None,
        state=s.state,
        first_try_success=False,
        rating_after=rating_after,
    )

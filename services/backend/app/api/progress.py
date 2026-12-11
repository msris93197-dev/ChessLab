"""Progress that tells the truth: separate practice from real games, always show sample sizes."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.pipeline import PIPELINE_VERSION
from app.db import get_db
from app.learning.elo import DEFAULT_RATING, is_provisional, updated_rating
from app.learning.selector import CONCEPTS
from app.models import AnalysisRun, Game, PracticeSession, Puzzle, TacticalEvidence, Visitor
from app.security import current_visitor

router = APIRouter(prefix="/v1", tags=["progress"])


class PracticeStats(BaseModel):
    concept: str
    mode: str
    attempts: int
    first_try_unassisted: int
    rate: float | None
    small_sample: bool
    mean_puzzle_rating: float | None
    first_at: datetime | None
    last_at: datetime | None


class ConceptProgress(BaseModel):
    concept: str
    rating: float | None
    rating_attempts: int
    provisional: bool
    practice: PracticeStats
    assessment: PracticeStats
    practice_exercises_available: int
    assessment_exercises_available: int
    games_analyzed: int
    missed_in_games: int
    missed_per_10_games: float | None


class ProgressOut(BaseModel):
    concepts: list[ConceptProgress]
    note: str


def _stats(db: Session, visitor: Visitor, concept: str, mode: str) -> PracticeStats:
    row = db.execute(
        select(
            func.count(),
            func.count().filter(PracticeSession.first_try_success.is_(True)),
            func.avg(Puzzle.rating),
            func.min(PracticeSession.finished_at),
            func.max(PracticeSession.finished_at),
        )
        .select_from(PracticeSession)
        .join(Puzzle, Puzzle.id == PracticeSession.puzzle_id)
        .where(
            PracticeSession.owner_id == visitor.id,
            PracticeSession.concept == concept,
            PracticeSession.mode == mode,
            PracticeSession.state.in_(("solved", "failed")),
        )
    ).one()
    attempts, good, mean_rating, first, last = row
    return PracticeStats(
        concept=concept,
        mode=mode,
        attempts=attempts,
        first_try_unassisted=good,
        rate=(good / attempts) if attempts else None,
        small_sample=attempts < 20,
        mean_puzzle_rating=float(mean_rating) if mean_rating is not None else None,
        first_at=first,
        last_at=last,
    )


def _practice_rating(db: Session, visitor: Visitor, concept: str) -> tuple[float | None, int]:
    """Rebuild the displayed rating from practice sessions only; blind tests stay separate."""
    attempts = db.execute(
        select(Puzzle.rating, PracticeSession.first_try_success)
        .select_from(PracticeSession)
        .join(Puzzle, Puzzle.id == PracticeSession.puzzle_id)
        .where(
            PracticeSession.owner_id == visitor.id,
            PracticeSession.concept == concept,
            PracticeSession.mode == "practice",
            PracticeSession.rating_applied.is_(True),
            PracticeSession.state.in_(("solved", "failed")),
        )
        .order_by(PracticeSession.finished_at, PracticeSession.id)
    ).all()
    if not attempts:
        return None, 0
    rating = DEFAULT_RATING
    for count, (puzzle_rating, first_try_success) in enumerate(attempts):
        rating = updated_rating(rating, count, puzzle_rating, bool(first_try_success))
    return rating, len(attempts)


@router.get("/progress", response_model=ProgressOut)
def progress(visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> ProgressOut:
    games_analyzed = (
        db.scalar(
            select(func.count())
            .select_from(AnalysisRun)
            .join(Game, Game.id == AnalysisRun.game_id)
            .where(
                Game.owner_id == visitor.id,
                AnalysisRun.pipeline_version == PIPELINE_VERSION,
                AnalysisRun.state.in_(("succeeded", "partial")),
            )
        )
        or 0
    )
    out = []
    for concept in CONCEPTS:
        practice_rating, practice_attempts = _practice_rating(db, visitor, concept)
        missed = (
            db.scalar(
                select(func.count())
                .select_from(TacticalEvidence)
                .join(AnalysisRun, AnalysisRun.id == TacticalEvidence.analysis_run_id)
                .join(Game, Game.id == TacticalEvidence.game_id)
                .where(
                    Game.owner_id == visitor.id,
                    TacticalEvidence.concept == concept,
                    AnalysisRun.pipeline_version == PIPELINE_VERSION,
                    AnalysisRun.state.in_(("succeeded", "partial")),
                )
            )
            or 0
        )
        practice_available = (
            db.scalar(select(func.count()).select_from(Puzzle).where(Puzzle.concept == concept, Puzzle.pool == "practice")) or 0
        )
        assessment_available = (
            db.scalar(select(func.count()).select_from(Puzzle).where(Puzzle.concept == concept, Puzzle.pool == "assessment")) or 0
        )
        out.append(
            ConceptProgress(
                concept=concept,
                rating=practice_rating,
                rating_attempts=practice_attempts,
                provisional=is_provisional(practice_attempts),
                practice=_stats(db, visitor, concept, "practice"),
                assessment=_stats(db, visitor, concept, "assessment"),
                practice_exercises_available=practice_available,
                assessment_exercises_available=assessment_available,
                games_analyzed=games_analyzed,
                missed_in_games=missed,
                missed_per_10_games=(10 * missed / games_analyzed) if games_analyzed else None,
            )
        )
    return ProgressOut(
        concepts=out,
        note=(
            "Practice ratings are a provisional local scale, not your playing Elo or Lichess rating. "
            "Blind-assessment results are reported separately from labelled practice. "
            f"Real-game findings use {PIPELINE_VERSION} and the current analysis budget, not a complete census."
        ),
    )

"""Chooses the next exercise. Every choice is logged with its reason and predicted probability."""

import random
import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.learning.elo import DEFAULT_RATING, MODEL_VERSION, TARGET_SUCCESS, expected_score, target_puzzle_rating
from app.models import ConceptRating, PracticeSession, Puzzle

EXPLORE_RATE = 0.15  # sometimes try a harder puzzle so the rating can move up
CONCEPTS = ("fork", "hanging_piece")
CONCEPT_LABELS = {
    "fork": ("Forks", "Find the fork: one move that attacks two pieces."),
    "hanging_piece": ("Hanging pieces", "Win the hanging piece."),
}


@dataclass
class Selection:
    puzzle: Puzzle
    rating_before: float
    predicted_p: float
    reason: str
    exposure_count: int


def concept_rating(db: Session, owner_id: uuid.UUID, concept: str, lock: bool = False) -> ConceptRating:
    """Get-or-create without a race: two simultaneous requests cannot both insert the same row.
    (A Python "if row is None: add()" check is NOT safe: both requests see None, then one crashes.)
    With lock=True the row stays locked until commit, so concurrent rating updates cannot overwrite each other."""
    db.execute(
        pg_insert(ConceptRating)
        .values(owner_id=owner_id, concept=concept, rating=DEFAULT_RATING, attempts=0, model_version=MODEL_VERSION)
        .on_conflict_do_nothing(index_elements=["owner_id", "concept"])
    )
    return db.get(ConceptRating, (owner_id, concept), with_for_update=lock, populate_existing=True)


def choose(db: Session, owner_id: uuid.UUID, concept: str, mode: str, rng: random.Random | None = None) -> Selection:
    rng = rng or random.Random()
    rating = concept_rating(db, owner_id, concept)
    explore = rng.random() < EXPLORE_RATE
    target_p = 0.5 if explore else TARGET_SUCCESS
    target = target_puzzle_rating(rating.rating, target_p)
    pool = "assessment" if mode == "assessment" else "practice"
    seen = select(PracticeSession.puzzle_id).where(PracticeSession.owner_id == owner_id)
    for window in (75, 150, 300, 600, 1200):
        puzzle = db.scalar(
            select(Puzzle)
            .where(
                Puzzle.pool == pool,
                Puzzle.concept == concept,
                Puzzle.rating.between(target - window, target + window),
                Puzzle.id.not_in(seen),
            )
            .order_by(func.random())
            .limit(1)
        )
        if puzzle is not None:
            exposures = (
                db.scalar(
                    select(func.count())
                    .select_from(PracticeSession)
                    .where(PracticeSession.owner_id == owner_id, PracticeSession.concept == concept)
                )
                or 0
            )
            reason = f"{'explore' if explore else 'target'}_p{int(target_p * 100)}_window{window}"
            return Selection(puzzle, rating.rating, expected_score(rating.rating, puzzle.rating), reason, exposures)
    raise ApiError(404, "NO_PUZZLE_AVAILABLE", "You have solved every available exercise for this idea.")

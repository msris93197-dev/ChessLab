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
# P16.14: every concept the review can name has puzzles, a rating, a hint and a Progress row.
CONCEPTS = ("fork", "pin", "skewer", "discovered_attack", "mate", "back_rank_mate", "hanging_piece")
CONCEPT_LABELS = {
    "fork": ("Forks", "Find the fork: one move that attacks two pieces."),
    "pin": ("Pins", "Find the pin: attack a piece that cannot move without exposing a more valuable one."),
    "skewer": ("Skewers", "Find the skewer: attack a valuable piece and win the one behind it."),
    "discovered_attack": ("Discovered attacks", "Move one piece out of the way so that two attacks start at once."),
    "mate": ("Mate in 1 or 2", "Find the forced checkmate."),
    "back_rank_mate": ("Back-rank mates", "Checkmate the king on its own back rank."),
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


def assessment_concept(db: Session, owner_id: uuid.UUID, rng: random.Random | None = None) -> str:
    """P16.14: blind assessment draws from every concept. Pick the one with the fewest blind attempts so far (ties at
    random), among concepts that have assessment puzzles, so each concept gets measured about equally often."""
    rng = rng or random.Random()
    available = set(
        db.scalars(select(Puzzle.concept).where(Puzzle.pool == "assessment", Puzzle.concept.in_(CONCEPTS)).distinct())
    )
    if not available:
        raise ApiError(404, "NO_PUZZLE_AVAILABLE", "There are no blind-assessment exercises yet.")
    done = dict(
        db.execute(
            select(PracticeSession.concept, func.count())
            .where(PracticeSession.owner_id == owner_id, PracticeSession.mode == "assessment")
            .group_by(PracticeSession.concept)
        ).all()
    )
    fewest = min(done.get(c, 0) for c in available)
    return rng.choice(sorted(c for c in available if done.get(c, 0) == fewest))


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

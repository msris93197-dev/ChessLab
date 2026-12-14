"""Moving a guest's data into an account (P15.13).

Everything happens in the caller's transaction: either every row moves and the guest is deleted, or nothing
changes. Deleting the guest visitor is what invalidates the guest token (it is looked up by its hash)."""

import uuid

from sqlalchemy import and_, delete, exists, select, update
from sqlalchemy.orm import Session, aliased

from app.models import ConceptRating, Game, ImportRun, Job, OAuthState, PracticeSession, Visitor


def claim_guest_data(db: Session, guest_id: uuid.UUID, owner_id: uuid.UUID) -> dict[str, int]:
    if guest_id == owner_id:
        return {"games": 0, "imports": 0, "practice_sessions": 0, "ratings": 0}

    # Games: the account may already have the same game (same source and id, e.g. imported on both devices).
    # Keep the account's copy; the guest's copy and its analysis go with the guest.
    mine = aliased(Game)
    duplicate = exists(
        select(mine.id).where(mine.owner_id == owner_id, mine.source == Game.source, mine.source_game_id == Game.source_game_id)
    )
    db.execute(delete(Game).where(Game.owner_id == guest_id, duplicate))
    games = db.execute(update(Game).where(Game.owner_id == guest_id).values(owner_id=owner_id)).rowcount

    imports = db.execute(update(ImportRun).where(ImportRun.owner_id == guest_id).values(owner_id=owner_id)).rowcount
    db.execute(update(Job).where(Job.owner_id == guest_id).values(owner_id=owner_id))
    sessions = db.execute(update(PracticeSession).where(PracticeSession.owner_id == guest_id).values(owner_id=owner_id)).rowcount

    # Ratings: one per concept. Where both have one, keep the rating built from more attempts.
    guest_r, acct_r = aliased(ConceptRating), aliased(ConceptRating)
    db.execute(
        delete(ConceptRating).where(
            ConceptRating.owner_id == owner_id,
            exists(
                select(guest_r.concept).where(
                    and_(
                        guest_r.owner_id == guest_id,
                        guest_r.concept == ConceptRating.concept,
                        guest_r.attempts > ConceptRating.attempts,
                    )
                )
            ),
        )
    )
    db.execute(
        delete(ConceptRating).where(
            ConceptRating.owner_id == guest_id,
            exists(select(acct_r.concept).where(acct_r.owner_id == owner_id, acct_r.concept == ConceptRating.concept)),
        )
    )
    ratings = db.execute(update(ConceptRating).where(ConceptRating.owner_id == guest_id).values(owner_id=owner_id)).rowcount

    db.execute(delete(OAuthState).where(OAuthState.visitor_id == guest_id))
    db.execute(delete(Visitor).where(Visitor.id == guest_id))  # the guest token stops working here
    return {"games": games, "imports": imports, "practice_sessions": sessions, "ratings": ratings}

"""Queue current-version analysis for every stored game: python -m app.backfill"""

from sqlalchemy import select

from app.analysis.pipeline import PIPELINE_VERSION
from app.db import SessionLocal
from app.jobs.queue import enqueue
from app.models import Game


def main() -> int:
    queued = 0
    with SessionLocal() as db:
        games = db.execute(select(Game.id, Game.owner_id).order_by(Game.created_at, Game.id))
        for game_id, owner_id in games:
            enqueue(
                db,
                kind="analyze_game",
                payload={"game_id": str(game_id)},
                owner_id=owner_id,
                priority=-10,
                dedupe_key=f"analyze:{game_id}:{PIPELINE_VERSION}",
            )
            queued += 1
        db.commit()
    print(f"Queued or already present {queued} analysis jobs for {PIPELINE_VERSION}.")
    return queued


if __name__ == "__main__":
    main()

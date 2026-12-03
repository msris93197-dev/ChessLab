"""Idempotent data loading:  python -m app.seed puzzles data/puzzles_subset.csv

Running it twice must not create duplicates (ON CONFLICT DO NOTHING on the primary key).
"""

import csv
import json
import sys

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db import SessionLocal
from app.models import Puzzle

BATCH = 500


def seed_puzzles(path: str) -> int:
    inserted = 0
    with open(path, newline="", encoding="utf-8") as fh, SessionLocal() as db:
        batch = []
        for row in csv.DictReader(fh):
            batch.append(
                {
                    "id": row["id"],
                    "source_fen": row["source_fen"],
                    "setup_uci": row["setup_uci"],
                    "playable_fen": row["playable_fen"],
                    "solution_uci": json.loads(row["solution_uci"]),
                    "rating": int(row["rating"]),
                    "rating_deviation": int(row["rating_deviation"]),
                    "popularity": int(row["popularity"]),
                    "nb_plays": int(row["nb_plays"]),
                    "themes": json.loads(row["themes"]),
                    "concept": row["concept"],
                    "pool": row["pool"],
                    "game_url": row["game_url"],
                    "dataset_version": row["dataset_version"],
                }
            )
            if len(batch) >= BATCH:
                inserted += _flush(db, batch)
                batch = []
        if batch:
            inserted += _flush(db, batch)
        db.commit()
    return inserted


def _flush(db, batch: list[dict]) -> int:
    # RETURNING lists only the rows actually inserted (skipped duplicates return nothing).
    inserted = db.execute(pg_insert(Puzzle).values(batch).on_conflict_do_nothing(index_elements=["id"]).returning(Puzzle.id))
    return len(inserted.all())


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "puzzles":
        sys.exit("usage: python -m app.seed puzzles <csv>")
    print(f"inserted {seed_puzzles(sys.argv[2])} new puzzles")

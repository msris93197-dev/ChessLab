"""Builds the public demo:  python -m app.make_demo sample.pgn white data/demo_review.json

Runs the real pipeline once on a sample game and freezes the result as JSON, so the demo works
even when the engine, the database or Lichess is unavailable.
"""

import json
import sys
import uuid

from app.analysis.pipeline import PIPELINE_VERSION, analyze_game
from app.config import get_settings
from app.domain.pgn import parse_single
from app.jobs.handlers import evaluator


def main(pgn_path: str, color: str, out_path: str) -> None:
    parsed = parse_single(open(pgn_path, encoding="utf-8").read())
    ev = evaluator()
    result = analyze_game(
        parsed.initial_fen, parsed.moves_uci, color, ev, max_candidates=get_settings().max_candidates_per_position
    )
    review = {
        "game_id": str(uuid.UUID(int=0)),
        "pgn": parsed.pgn,
        "initial_fen": parsed.initial_fen,
        "player_color": color,
        "analysis_state": "succeeded" if result.complete else "partial",
        "pipeline_version": PIPELINE_VERSION,
        "engine": ev.name,
        "limits": ev.limits,
        "positions_total": result.positions_total,
        "positions_analyzed": result.positions_analyzed,
        "findings": [{"id": str(uuid.uuid4()), **f} for f in result.findings],
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(review, fh, indent=2)
    ev.close()
    print(f"wrote {out_path}: {len(result.findings)} findings")


if __name__ == "__main__":
    main(*sys.argv[1:4])

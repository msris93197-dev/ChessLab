"""Draws the Task A labelling sample (real-game player turns) from the local database, BEFORE any labelling.

Run from services/backend so `app` imports work (Compose `db` must be up):

  cd services/backend
  uv run python ../../evaluation/sample_positions.py --out ../../evaluation/labels/real_positions_v1.csv

Strata (see evaluation/SPEC.md, "Dataset and sample plan"):
  positive  every stored forks-v1 knight-fork finding (detector positives)
  hard      player turns with a geometric knight-fork candidate that was NOT reported
            (pinned or capturable knights, defended targets, equal alternatives, the fork actually played)
  random    other player turns, uniformly at random
At most --per-game positions come from one game in the hard and random strata, so no single game dominates.

The labelling CSV has NO detector output and is shuffled. The stratum of each position goes to a separate
file (real_positions_v1.strata.csv): do not open it until labelling is finished.
No engine is used here: strata come from stored findings and from move geometry only.
"""

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import chess
from sqlalchemy import select

# `python path/to/script.py` puts the SCRIPT's folder on sys.path, not the current folder: add the backend.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "backend"))
from app.analysis.forks import knight_fork_candidates  # noqa: E402
from app.analysis.pipeline import PIPELINE_VERSION  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.domain.pgn import parse_single  # noqa: E402
from app.models import AnalysisRun, Game, TacticalEvidence  # noqa: E402

COLUMNS = [
    "position_id",
    "source_game",
    "start_fen",
    "history_uci",
    "actual_uci",
    "player_color",
    "label_missed_knight_fork",
    "reviewer",
    "second_reviewer_label",
    "notes",
    "fen",
    "analysis_url",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--hard", type=int, default=60)
    ap.add_argument("--random", type=int, default=130)
    ap.add_argument("--per-game", type=int, default=2)
    ap.add_argument("--min-ply", type=int, default=6, help="skip the first moves of the opening (book moves)")
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    with SessionLocal() as db:
        games = db.scalars(
            select(Game)
            .join(AnalysisRun, AnalysisRun.game_id == Game.id)
            .where(Game.source == "lichess", AnalysisRun.state == "succeeded", AnalysisRun.pipeline_version == PIPELINE_VERSION)
            .order_by(Game.id)
        ).all()
        positives = {
            (e.game_id, e.ply)
            for e in db.scalars(select(TacticalEvidence).where(TacticalEvidence.concept == "knight_fork")).all()
        }

    frame: dict[str, list[dict]] = defaultdict(list)
    players: Counter = Counter()
    for game in games:
        parsed = parse_single(game.pgn)
        player = game.white_name if game.player_color == "white" else game.black_name
        players[player] += 1
        us = chess.WHITE if game.player_color == "white" else chess.BLACK
        board = chess.Board(parsed.initial_fen)
        for ply, uci in enumerate(parsed.moves_uci):
            if board.turn == us and (ply >= args.min_ply or (game.id, ply) in positives):
                if (game.id, ply) in positives:
                    stratum = "positive"
                elif knight_fork_candidates(board):
                    stratum = "hard"
                else:
                    stratum = "random"
                frame[stratum].append(
                    {
                        "game_id": game.id,
                        "source_game": f"lichess:{game.source_game_id}",
                        "start_fen": parsed.initial_fen,
                        "history_uci": " ".join(parsed.moves_uci[:ply]),
                        "actual_uci": uci,
                        "player_color": game.player_color,
                        "fen": board.fen(),
                    }
                )
            board.push_uci(uci)

    def draw(stratum: str, n: int, used: Counter) -> list[dict]:
        pool = frame[stratum][:]
        rng.shuffle(pool)
        picked = []
        for row in pool:
            if len(picked) == n:
                break
            if used[row["game_id"]] < args.per_game:
                used[row["game_id"]] += 1
                picked.append(row)
        return picked

    used: Counter = Counter()
    sample = [dict(r, stratum="positive") for r in frame["positive"]]
    sample += [dict(r, stratum="hard") for r in draw("hard", args.hard, used)]
    sample += [dict(r, stratum="random") for r in draw("random", args.random, used)]
    rng.shuffle(sample)  # the labeller must not be able to tell the strata apart by position in the file

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    strata_path = out.with_name(out.stem + ".strata.csv")
    with out.open("w", newline="", encoding="utf-8") as fh, strata_path.open("w", newline="", encoding="utf-8") as sh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        strata = csv.writer(sh, lineterminator="\n")
        strata.writerow(["position_id", "stratum"])
        for i, row in enumerate(sample, start=1):
            pid = f"RP-{i:03d}"
            writer.writerow(
                {
                    "position_id": pid,
                    "source_game": row["source_game"],
                    "start_fen": row["start_fen"],
                    "history_uci": row["history_uci"],
                    "actual_uci": row["actual_uci"],
                    "player_color": row["player_color"],
                    "label_missed_knight_fork": "",
                    "reviewer": "",
                    "second_reviewer_label": "",
                    "notes": "",
                    "fen": row["fen"],
                    "analysis_url": "https://lichess.org/analysis/" + row["fen"].replace(" ", "_"),
                }
            )
            strata.writerow([pid, row["stratum"]])

    manifest = {
        "sample": out.name,
        "created": date.today().isoformat(),
        "seed": args.seed,
        "pipeline_version_for_strata": PIPELINE_VERSION,
        "frame": "player turns in imported Lichess games with a succeeded forks-v1 analysis run",
        "games": len(games),
        "players": dict(players),
        "frame_size": {k: len(v) for k, v in frame.items()},
        "sample_size": dict(Counter(r["stratum"] for r in sample)),
        "settings": {"hard": args.hard, "random": args.random, "per_game": args.per_game, "min_ply": args.min_ply},
        "note": "Detector positives and hard negatives are over-sampled; weight by frame_size / sample_size per stratum "
        "when estimating rates for the whole frame.",
    }
    out.with_name(out.stem + ".manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

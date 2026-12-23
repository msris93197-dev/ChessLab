"""Draws a real-game labelling sample (player turns) from the local database, BEFORE any labelling.

Run from services/backend so `app` imports work (Compose `db` must be up):

  cd services/backend
  uv run python ../../evaluation/sample_positions.py --out ../../evaluation/labels/real_positions_v1.csv
  uv run python ../../evaluation/sample_positions.py --concept hanging_piece --positives 40 --hard 40 \
      --contact 30 --random 50 --seed 20261211 --prefix HP --out ../../evaluation/labels/hanging_positions_v1.csv
  uv run python ../../evaluation/sample_positions.py --concept fork --positives 60 --hard 90 --random 60 \
      --seed 20261215 --prefix FK --out ../../evaluation/labels/fork_positions_v1.csv

Strata for knight_fork (Task A, see evaluation/SPEC.md):
  positive  every stored knight-fork finding (detector positives)
  hard      player turns with a geometric knight-fork candidate that was NOT reported
            (pinned or capturable knights, defended targets, equal alternatives, the fork actually played)
  random    other player turns, uniformly at random
Strata for hanging_piece (Task C):
  positive  stored hanging-piece findings (detector positives), --positives of them at random
  hard      turns that pass the cheap filter (hanging_candidate) but were NOT reported
            (sound sacrifices, recaptures, pieces that only look loose)
  contact   turns after which the opponent can capture one of our non-pawn pieces but the filter
            rejects it (defended pieces, equal trades, the known first-capture limitation)
  random    other player turns, uniformly at random
Strata for pin, skewer, discovered_attack and mate (P16.13): these run only in the mistake check, so no findings are
stored to draw positives from. Instead:
  candidate  player turns where the detector's cheap geometry has a candidate (evaluation/find_examples.py geometry():
             for mate, a mate in 1 on the board or a move played that allows one); --hard of them
  random     other player turns, uniformly at random
The detector itself runs at scoring time (run_eval.py real-games-<concept>), so precision and recall are measured
on the same rows. Mates in 2 are only in the random stratum, so recall for them rests on few rows: say so.
Strata for fork (Task E, P16.08: forks by any piece):
  positive  stored fork findings (detector positives), --positives of them at random
  hard-<piece>  player turns with a geometric fork candidate (best target set first) that was NOT reported, split
            evenly over the forking pieces (pawn, knight, bishop, rook, queen, king), so every piece is represented
  random    other player turns, uniformly at random
At most --per-game positions come from one game in the non-positive strata, so no single game dominates.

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
from find_examples import geometry  # noqa: E402  (this folder is on sys.path: the script's own folder)

from app.analysis.forks import fork_candidates, knight_fork_candidates  # noqa: E402
from app.analysis.hanging import hanging_candidate  # noqa: E402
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
    "label",
    "reviewer",
    "second_reviewer_label",
    "notes",
    "fen",
    "analysis_url",
]


LABEL_COLUMNS = {
    "knight_fork": "label_missed_knight_fork",
    "hanging_piece": "label_left_piece_hanging",
    "fork": "label_missed_fork",
    "pin": "label_missed_pin",  # P16.13
    "skewer": "label_missed_skewer",
    "discovered_attack": "label_missed_discovered",
    "mate": "label_mate",  # missed OR allowed mate in 1 or 2
}
TACTICS = ("pin", "skewer", "discovered_attack", "mate")  # P16.13: strata from geometry, no stored positives
PIECES = ["pawn", "knight", "bishop", "rook", "queen", "king"]


def hanging_stratum(board: chess.Board, move: chess.Move) -> str:
    """Geometry only, no engine: does the cheap filter pass, or can the opponent at least take a non-pawn piece?"""
    if hanging_candidate(board, move):
        return "hard"
    after = board.copy(stack=False)
    after.push(move)
    for reply in after.legal_moves:
        victim = after.piece_at(reply.to_square)
        if victim is not None and victim.color == board.turn and victim.piece_type not in (chess.PAWN, chess.KING):
            return "contact"
    return "random"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--concept", choices=["knight_fork", "hanging_piece", "fork", *TACTICS], default="knight_fork")
    ap.add_argument("--positives", type=int, default=0, help="how many detector positives (0 = all)")
    ap.add_argument("--pipeline-version", default=PIPELINE_VERSION, help="runs (and findings) of this version only")
    ap.add_argument("--contact", type=int, default=0, help="hanging_piece: size of the contact stratum")
    ap.add_argument("--prefix", default="RP", help="position id prefix")
    ap.add_argument("--hard", type=int, default=60)
    ap.add_argument("--random", type=int, default=130)
    ap.add_argument("--per-game", type=int, default=2)
    ap.add_argument("--min-ply", type=int, default=6, help="skip the first moves of the opening (book moves)")
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    label_column = LABEL_COLUMNS[args.concept]
    columns = [label_column if c == "label" else c for c in COLUMNS]
    if args.concept == "fork":
        columns.insert(columns.index(label_column) + 1, "label_piece")  # which piece forks, when the label is 1
    version = args.pipeline_version

    with SessionLocal() as db:
        games = db.scalars(
            select(Game)
            .join(AnalysisRun, AnalysisRun.game_id == Game.id)
            .where(Game.source == "lichess", AnalysisRun.state == "succeeded", AnalysisRun.pipeline_version == version)
            .order_by(Game.id)
        ).all()
        positives = {
            (e.game_id, e.ply)
            for e in db.scalars(
                select(TacticalEvidence)
                .join(AnalysisRun, AnalysisRun.id == TacticalEvidence.analysis_run_id)
                .where(TacticalEvidence.concept == args.concept, AnalysisRun.pipeline_version == version)
            ).all()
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
                elif args.concept == "knight_fork":
                    stratum = "hard" if knight_fork_candidates(board) else "random"
                elif args.concept in TACTICS:
                    stratum = "candidate" if geometry(args.concept, board, chess.Move.from_uci(uci)) else "random"
                elif args.concept == "fork":
                    move = chess.Move.from_uci(uci)
                    others = [c for c in fork_candidates(board) if c.move != move]
                    stratum = f"hard-{others[0].piece}" if others else "random"
                else:
                    stratum = hanging_stratum(board, chess.Move.from_uci(uci))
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
    if args.positives:
        pool = frame["positive"][:]
        rng.shuffle(pool)
        sample = [dict(r, stratum="positive") for r in pool[: args.positives]]
    else:
        sample = [dict(r, stratum="positive") for r in frame["positive"]]
    if args.concept == "fork":
        # Split the hard negatives evenly over the pieces; a piece with too few turns leaves its share to the others.
        hard_strata = [f"hard-{p}" for p in PIECES if frame[f"hard-{p}"]]
        left = args.hard
        for i, stratum in enumerate(hard_strata):
            share = left // (len(hard_strata) - i)
            picked = draw(stratum, share, used)
            sample += [dict(r, stratum=stratum) for r in picked]
            left -= len(picked)
    elif args.concept in TACTICS:
        sample += [dict(r, stratum="candidate") for r in draw("candidate", args.hard, used)]
    else:
        sample += [dict(r, stratum="hard") for r in draw("hard", args.hard, used)]
    if args.contact:
        sample += [dict(r, stratum="contact") for r in draw("contact", args.contact, used)]
    sample += [dict(r, stratum="random") for r in draw("random", args.random, used)]
    rng.shuffle(sample)  # the labeller must not be able to tell the strata apart by position in the file

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    strata_path = out.with_name(out.stem + ".strata.csv")
    with out.open("w", newline="", encoding="utf-8") as fh, strata_path.open("w", newline="", encoding="utf-8") as sh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        strata = csv.writer(sh, lineterminator="\n")
        strata.writerow(["position_id", "stratum"])
        for i, row in enumerate(sample, start=1):
            pid = f"{args.prefix}-{i:03d}"
            writer.writerow(
                {
                    "position_id": pid,
                    "source_game": row["source_game"],
                    "start_fen": row["start_fen"],
                    "history_uci": row["history_uci"],
                    "actual_uci": row["actual_uci"],
                    "player_color": row["player_color"],
                    label_column: "",
                    **({"label_piece": ""} if args.concept == "fork" else {}),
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
        "concept": args.concept,
        "created": date.today().isoformat(),
        "seed": args.seed,
        "pipeline_version_for_strata": version,
        "frame": f"player turns in imported Lichess games with a succeeded {version} analysis run",
        "games": len(games),
        "players": dict(players),
        "frame_size": {k: len(v) for k, v in frame.items()},
        "sample_size": dict(Counter(r["stratum"] for r in sample)),
        "settings": {
            "positives": args.positives or "all",
            "hard": args.hard,
            "contact": args.contact,
            "random": args.random,
            "per_game": args.per_game,
            "min_ply": args.min_ply,
        },
        "note": "Detector positives and hard negatives are over-sampled; weight by frame_size / sample_size per stratum "
        "when estimating rates for the whole frame.",
    }
    out.with_name(out.stem + ".manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

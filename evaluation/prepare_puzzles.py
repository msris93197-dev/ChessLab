"""Builds a small, validated, versioned puzzle subset from the Lichess puzzle export (CC0).

Download first (about 300 MB compressed):  https://database.lichess.org/lichess_db_puzzle.csv.zst
Run:  python evaluation/prepare_puzzles.py --input lichess_db_puzzle.csv.zst --out data/puzzles_subset.csv

CSV columns: PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags
FEN is the position BEFORE the opponent's move; Moves[0] is that setup move; the solver starts at Moves[1].
"""

import argparse
import csv
import hashlib
import io
import json
import random
from collections import defaultdict
from datetime import date
from pathlib import Path

import chess
import zstandard

RATING_BINS = list(range(600, 2800, 200))  # 600-800, 800-1000, ... 2600-2800


# P16.14: Lichess theme -> concept, in priority order (a puzzle tagged with several themes gets the first match).
# Mates first, and only mates in 1 or 2, like the detector (MAX_MATE = 2); a back-rank mate is its own concept.
THEME_ORDER = [
    ("fork", "fork"),
    ("pin", "pin"),
    ("skewer", "skewer"),
    ("discoveredAttack", "discovered_attack"),
    ("hangingPiece", "hanging_piece"),
]
SHORT_MATES = {"mateIn1", "mateIn2"}


def concept_of(board_after_setup: chess.Board, solver_first: chess.Move, themes: set[str]) -> str | None:
    """P16.07: a "fork" puzzle counts whatever piece forks (knights only before). P16.14: every concept."""
    if themes & SHORT_MATES:
        return "back_rank_mate" if "backRankMate" in themes else "mate"
    for theme, concept in THEME_ORDER:
        if theme in themes:
            return concept
    return None


def pool_of(puzzle_id: str) -> str:
    """Deterministic split by id hash: the same puzzle always lands in the same pool."""
    bucket = int(hashlib.sha256(puzzle_id.encode()).hexdigest(), 16) % 100
    return "eval" if bucket < 10 else "assessment" if bucket < 20 else "practice"


def validate(fen: str, moves: list[str]) -> tuple[chess.Board, str] | None:
    try:
        board = chess.Board(fen)
        for uci in moves:
            move = chess.Move.from_uci(uci)
            if move not in board.legal_moves:
                return None
            board.push(move)
        playable = chess.Board(fen)
        playable.push_uci(moves[0])
        return playable, playable.fen()
    except ValueError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--per-concept", type=int, default=2000)
    ap.add_argument("--min-plays", type=int, default=300)
    ap.add_argument("--max-deviation", type=int, default=90)
    ap.add_argument("--min-popularity", type=int, default=80)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    per_bin = max(1, args.per_concept // len(RATING_BINS))
    reservoirs: dict[tuple[str, int], list[dict]] = defaultdict(list)
    seen: dict[tuple[str, int], int] = defaultdict(int)
    scanned = 0

    with open(args.input, "rb") as raw:
        text = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(raw), encoding="utf-8")
        for row in csv.DictReader(text):
            scanned += 1
            if scanned % 500_000 == 0:
                print(f"scanned {scanned:,} rows", flush=True)
            if int(row["NbPlays"]) < args.min_plays or int(row["RatingDeviation"]) > args.max_deviation:
                continue
            if int(row["Popularity"]) < args.min_popularity:
                continue
            moves = row["Moves"].split()
            if len(moves) < 2:
                continue
            checked = validate(row["FEN"], moves)
            if checked is None:
                continue
            playable_board, playable_fen = checked
            concept = concept_of(playable_board, chess.Move.from_uci(moves[1]), set(row["Themes"].split()))
            rating = int(row["Rating"])
            if concept is None or not (RATING_BINS[0] <= rating < RATING_BINS[-1] + 200):
                continue
            key = (concept, (rating - RATING_BINS[0]) // 200)
            item = {
                "id": row["PuzzleId"],
                "source_fen": row["FEN"],
                "setup_uci": moves[0],
                "playable_fen": playable_fen,
                "solution_uci": json.dumps(moves[1:]),
                "rating": rating,
                "rating_deviation": int(row["RatingDeviation"]),
                "popularity": int(row["Popularity"]),
                "nb_plays": int(row["NbPlays"]),
                "themes": json.dumps(row["Themes"].split()),
                "concept": concept,
                "pool": pool_of(row["PuzzleId"]),
                "game_url": row["GameUrl"],
            }
            # Reservoir sampling: a uniform sample per bin without holding millions of rows in memory.
            seen[key] += 1
            bucket = reservoirs[key]
            if len(bucket) < per_bin:
                bucket.append(item)
            else:
                j = rng.randrange(seen[key])
                if j < per_bin:
                    bucket[j] = item

    version = f"lichess-puzzles-{date.today().isoformat()}-seed{args.seed}"
    rows = sorted((dict(item, dataset_version=version) for b in reservoirs.values() for item in b), key=lambda r: r["id"])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        # "\n" endings: Git (core.autocrlf=input) would turn "\r\n" into "\n" on commit and break the sha256.
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        counts[r["concept"]][r["pool"]] += 1
    manifest = {
        "dataset_version": version,
        "source": "https://database.lichess.org/#puzzles",
        "license": "CC0",
        "input_file": Path(args.input).name,
        "rows_scanned": scanned,
        "rows_written": len(rows),
        "filters": {k: v for k, v in vars(args).items() if k not in ("input", "out")},
        "counts": {c: dict(p) for c, p in counts.items()},
        "sha256": digest,
    }
    manifests = out.parent / "manifests"  # next to the CSV, whatever folder the script is run from
    manifests.mkdir(parents=True, exist_ok=True)
    (manifests / f"{version}.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

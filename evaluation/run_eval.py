"""Versioned evaluation of the knight-fork detector. Run from services/backend so `app` imports work:

  cd services/backend
  uv run python ../../evaluation/run_eval.py real-games ../../evaluation/labels/real_positions_v1.csv
  uv run python ../../evaluation/run_eval.py puzzles ../../data/puzzles_subset.csv
  uv run python ../../evaluation/run_eval.py real-games-hanging ../../evaluation/labels/hanging_positions_v1.csv
  uv run python ../../evaluation/run_eval.py puzzles-hanging ../../data/puzzles_subset.csv

Four DIFFERENT tasks, reported separately (evaluation/SPEC.md):
  real-games:         A. "was a beneficial knight fork MISSED at this player turn?"   (labelled positions)
  puzzles:            B. "does a beneficial knight fork EXIST in this position?"      (agreement with Lichess themes)
  real-games-hanging: C. "did this player move LEAVE A PIECE HANGING?"                (labelled positions)
  puzzles-hanging:    D. "did the puzzle's setup move leave a piece hanging?"        (agreement with Lichess themes)
"""
import csv
import json
import sys
from datetime import date
from pathlib import Path

import chess

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The Compose worker image installs the backend package at /app/app. When this
# script is bind-mounted under /evaluation, Python otherwise searches that
# directory but may not include the image's backend working directory.
backend_root = Path(__file__).resolve().parent.parent / "services" / "backend"
if backend_root.is_dir():
    sys.path.insert(0, str(backend_root))
elif Path("/app/app").is_dir():
    sys.path.insert(0, "/app")
from metrics import Confusion  # noqa: E402

from app.analysis.engine import MoveEval  # noqa: E402
from app.analysis.forks import knight_fork_candidates  # noqa: E402
from app.analysis.hanging import detect_hanging  # noqa: E402
from app.analysis.pipeline import PIPELINE_VERSION  # noqa: E402
from app.analysis.verify import verify_fork  # noqa: E402
from app.jobs.handlers import evaluator  # noqa: E402

FROZEN_THRESHOLDS = "MISS_THRESHOLD_CP=150, MIN_MATERIAL_GAIN=2, LINE_PLIES=10"  # freeze BEFORE the final test
FROZEN_HANGING = "BLUNDER_THRESHOLD_CP=200, LINE_PLIES=6, MIN_LOSS=2"
RULE3_TAG = "[rule3-limitation]"  # label note: a real hanging piece that the frozen rule 3 excludes (taxonomy Part 2, 6)


def board_from(row: dict) -> chess.Board:
    board = chess.Board(row["start_fen"])
    for uci in filter(None, row.get("history_uci", "").split()):
        board.push_uci(uci)  # history matters for repetition-aware engine analysis
    return board


def detect_missed(board: chess.Board, actual_uci: str, ev) -> bool:
    actual = chess.Move.from_uci(actual_uci)
    candidates = [c for c in knight_fork_candidates(board) if c.move != actual][:3]
    if not candidates:
        return False
    actual_eval = ev.eval_move(board, actual)
    return any(verify_fork(board, c, actual_eval, ev) for c in candidates)


def detect_exists(board: chess.Board, ev) -> bool:
    worst = MoveEval(cp=-10**6, mate=None, pv=[])  # "compared with doing nothing": isolates benefit verification
    return any(verify_fork(board, c, worst, ev) for c in knight_fork_candidates(board)[:3])


def real_games(path: str) -> dict:
    ev, confusion, errors = evaluator(), Confusion(), []
    for row in csv.DictReader(open(path, encoding="utf-8")):
        predicted = detect_missed(board_from(row), row["actual_uci"], ev)
        actual = row["label_missed_knight_fork"].strip() == "1"
        confusion.add(predicted, actual)
        if predicted != actual:
            errors.append({"position_id": row["position_id"], "predicted": predicted, "label": actual,
                           "notes": row.get("notes", "")})
    return {"task": "missed_knight_fork_in_real_games", "labels": path, **confusion.report(), "errors": errors}


def puzzles(path: str) -> dict:
    ev, confusion = evaluator(), Confusion()
    for row in csv.DictReader(open(path, encoding="utf-8")):
        if row["pool"] != "eval":
            continue  # only the frozen held-out pool; it is never served in practice
        board = chess.Board(row["playable_fen"])
        confusion.add(detect_exists(board, ev), row["concept"] == "knight_fork")
    return {"task": "knight_fork_theme_agreement_on_lichess_eval_pool", "dataset": path, **confusion.report(),
            "caveat": "Lichess themes are machine-generated; this is agreement, not ground truth."}


def real_games_hanging(path: str) -> dict:
    """Task C. '?' labels count as negative; `uncertain` lists them for the sensitivity check. `rule_conformance`
    re-scores with the rule-3-limitation positives as negatives: how well the code follows its own frozen rules."""
    ev, confusion, conformance, errors, uncertain = evaluator(), Confusion(), Confusion(), [], []
    for row in csv.DictReader(open(path, encoding="utf-8")):
        board = board_from(row)
        found = detect_hanging(board, chess.Move.from_uci(row["actual_uci"]), ev)
        predicted, label = found is not None, row["label_left_piece_hanging"].strip()
        actual = label == "1"
        confusion.add(predicted, actual)
        conformance.add(predicted, actual and RULE3_TAG not in row.get("notes", ""))
        if label == "?":
            uncertain.append({"position_id": row["position_id"], "predicted": predicted})
        if predicted != actual:
            errors.append({"position_id": row["position_id"], "predicted": predicted, "label": label,
                           "found": None if found is None else {"capture": found.capture.uci(), "gap_cp": found.gap_cp,
                                                                "loss": found.material_loss},
                           "notes": row.get("notes", "")})
    return {"task": "left_piece_hanging_in_real_games", "labels": path, **confusion.report(),
            "rule_conformance": conformance.report(), "uncertain": uncertain, "errors": errors}


def puzzles_hanging(path: str) -> dict:
    """Task D. A Lichess puzzle starts with the opponent's mistake (setup_uci) from source_fen: did that move
    leave a piece hanging? Positives: hanging_piece puzzles; negatives: the other eval-pool puzzles."""
    ev, confusion, errors = evaluator(), Confusion(), []
    for row in csv.DictReader(open(path, encoding="utf-8")):
        if row["pool"] != "eval":
            continue
        board = chess.Board(row["source_fen"])
        predicted = detect_hanging(board, chess.Move.from_uci(row["setup_uci"]), ev) is not None
        actual = row["concept"] == "hanging_piece"
        confusion.add(predicted, actual)
        if predicted != actual:
            errors.append({"puzzle_id": row["id"], "predicted": predicted, "concept": row["concept"], "themes": row["themes"]})
    return {"task": "hanging_piece_theme_agreement_on_lichess_eval_pool", "dataset": path, **confusion.report(),
            "errors": errors, "caveat": "Lichess themes are machine-generated; this is agreement, not ground truth."}


if __name__ == "__main__":
    mode, path = sys.argv[1], sys.argv[2]
    tasks = {"real-games": real_games, "puzzles": puzzles, "real-games-hanging": real_games_hanging,
             "puzzles-hanging": puzzles_hanging}
    report = tasks[mode](path)
    thresholds = FROZEN_HANGING if mode.endswith("-hanging") else FROZEN_THRESHOLDS
    suffix = sys.argv[3] if len(sys.argv) > 3 else ""  # e.g. "-rerun1"
    report.update({"pipeline_version": PIPELINE_VERSION, "thresholds": thresholds,
                   "engine": evaluator().name, "limits": evaluator().limits, "date": date.today().isoformat()})
    out = Path("../../evaluation/reports") / f"{mode}-{PIPELINE_VERSION}-{date.today().isoformat()}{suffix}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps({k: v for k, v in report.items() if k != "errors"}, indent=2, default=str))
    evaluator().close()

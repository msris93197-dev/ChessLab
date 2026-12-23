"""Versioned evaluation of the knight-fork detector. Run from services/backend so `app` imports work:

  cd services/backend
  uv run python ../../evaluation/run_eval.py real-games ../../evaluation/labels/real_positions_v1.csv
  uv run python ../../evaluation/run_eval.py puzzles ../../data/puzzles_subset.csv
  uv run python ../../evaluation/run_eval.py real-games-hanging ../../evaluation/labels/hanging_positions_v1.csv
  uv run python ../../evaluation/run_eval.py puzzles-hanging ../../data/puzzles_subset.csv
  uv run python ../../evaluation/run_eval.py real-games-fork ../../evaluation/labels/fork_positions_v1.csv
  uv run python ../../evaluation/run_eval.py puzzles-fork ../../data/puzzles_subset.csv
  uv run python ../../evaluation/run_eval.py real-games-pin ../../evaluation/labels/pin_positions_v1.csv
  uv run python ../../evaluation/run_eval.py puzzles-pin ../../data/puzzles_subset.csv
  (and the same for skewer, discovered_attack and mate)

Four DIFFERENT tasks, reported separately (evaluation/SPEC.md):
  real-games:         A. "was a beneficial knight fork MISSED at this player turn?"   (labelled positions)
  puzzles:            B. "does a beneficial knight fork EXIST in this position?"      (agreement with Lichess themes)
  real-games-hanging: C. "did this player move LEAVE A PIECE HANGING?"                (labelled positions)
  puzzles-hanging:    D. "did the puzzle's setup move leave a piece hanging?"        (agreement with Lichess themes)
  real-games-fork:    E. "was a beneficial fork by ANY piece missed?", overall and per piece (P16.08)
  puzzles-fork:       F. "does a beneficial fork exist?" on fork puzzles, per forking piece (P16.08)
  real-games-<c>:     G. "did the detector for concept c (pin, skewer, discovered_attack, mate) find what the label
                      says?" (P16.13; for mate: a missed OR allowed mate in 1 or 2)
  puzzles-<c>:        H. "does the detector find the idea?" on held-out puzzles of concept c (after P16.14)
"""
import csv
import json
import sys
from collections import defaultdict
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

from app.analysis.detectors import DETECTORS, Context, best_fork  # noqa: E402
from app.analysis.engine import MoveEval  # noqa: E402
from app.analysis.forks import ALL_PIECES, fork_candidates, knight_fork_candidates  # noqa: E402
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


def by_piece_report(table: dict) -> dict:
    return {piece: table[piece].report() for piece in ["pawn", "knight", "bishop", "rook", "queen", "king"] if piece in table}


def real_games_fork(path: str) -> dict:
    """Task E. Every piece is searched (ALL_PIECES), whatever FORK_PIECES says, so a switched-off piece can be measured
    again. Per piece: precision counts the detector's reports by forking piece; recall counts the labelled positives
    by the piece the labeller wrote in label_piece. '?' labels count as negative and are listed in `uncertain`."""
    ev, overall, errors, uncertain = evaluator(), Confusion(), [], []
    pieces: dict[str, Confusion] = defaultdict(Confusion)
    for row in csv.DictReader(open(path, encoding="utf-8")):
        board = board_from(row)
        found = best_fork(Context(board, 0, chess.Move.from_uci(row["actual_uci"]), ev, fork_pieces=ALL_PIECES))
        label, labelled_piece = row["label_missed_fork"].strip(), row.get("label_piece", "").strip().lower()
        positive = label == "1"
        overall.add(found is not None, positive)
        found_piece = found.candidate.piece if found else None
        if found:
            pieces[found_piece].add(True, positive and labelled_piece in ("", found_piece))
        if positive and labelled_piece and found_piece != labelled_piece:
            pieces[labelled_piece].add(False, True)
        if label == "?":
            uncertain.append({"position_id": row["position_id"], "predicted": found is not None, "piece": found_piece})
        if (found is not None) != positive or (found and positive and labelled_piece not in ("", found_piece)):
            errors.append({"position_id": row["position_id"], "label": label, "label_piece": labelled_piece,
                           "found": None if found is None else {"move": found.candidate.move.uci(), "piece": found_piece,
                                                                "gap_cp": found.gap, "gain": found.material_gain},
                           "notes": row.get("notes", "")})
    return {"task": "missed_fork_any_piece_in_real_games", "labels": path, **overall.report(),
            "by_piece": by_piece_report(pieces), "uncertain": uncertain, "errors": errors}


def puzzles_fork(path: str) -> dict:
    """Task F. Positives: eval-pool puzzles whose concept is fork, grouped by the piece that makes the first solving
    move. Negatives: the other eval-pool puzzles. Only meaningful once the puzzle subset has forks by every piece
    (prepare_puzzles.py after P16.07, re-run in P16.14)."""
    ev, overall = evaluator(), Confusion()
    pieces: dict[str, Confusion] = defaultdict(Confusion)
    worst = MoveEval(cp=-10**6, mate=None, pv=[])
    for row in csv.DictReader(open(path, encoding="utf-8")):
        if row["pool"] != "eval":
            continue
        board = chess.Board(row["playable_fen"])
        first = chess.Move.from_uci(json.loads(row["solution_uci"])[0])  # stored as a JSON list
        found = next((v for c in fork_candidates(board)[:3] if (v := verify_fork(board, c, worst, ev))), None)
        actual = row["concept"] in ("fork", "knight_fork")
        overall.add(found is not None, actual)
        if actual:
            piece = chess.piece_name(board.piece_type_at(first.from_square))
            pieces[piece].add(found is not None, True)
        elif found is not None:
            pieces[found.candidate.piece].add(True, False)
    return {"task": "fork_theme_agreement_on_lichess_eval_pool", "dataset": path, **overall.report(),
            "by_piece": by_piece_report(pieces),
            "caveat": "Lichess themes are machine-generated; this is agreement, not ground truth."}


TACTICS = {  # P16.13: concept -> (label column, concepts the detector may report for it)
    "pin": ("label_missed_pin", {"pin"}),
    "skewer": ("label_missed_skewer", {"skewer"}),
    "discovered_attack": ("label_missed_discovered", {"discovered_attack"}),
    "mate": ("label_mate", {"mate", "back_rank_mate"}),
}


def real_games_tactic(concept: str, path: str) -> dict:
    """Task G (P16.13). Runs the concept's detector exactly as the mistake check does (missed direction; for mate
    both directions) on every labelled turn. '?' labels count as negative and are listed in `uncertain`."""
    label_column, reported = TACTICS[concept]
    ev, confusion, errors, uncertain = evaluator(), Confusion(), [], []
    detect = DETECTORS[concept]
    for row in csv.DictReader(open(path, encoding="utf-8")):
        board = board_from(row)
        findings = [f for f in detect(Context(board, 0, chess.Move.from_uci(row["actual_uci"]), ev)) if f["concept"] in reported]
        label = row[label_column].strip()
        found = bool(findings)
        confusion.add(found, label == "1")
        if label == "?":
            uncertain.append({"position_id": row["position_id"], "predicted": found})
        if found != (label == "1"):
            errors.append({"position_id": row["position_id"], "label": label, "notes": row.get("notes", ""),
                           "found": [{k: f[k] for k in ("concept", "kind", "candidate_san", "line_san", "material_gain")}
                                     for f in findings]})
    return {"task": f"{concept}_in_real_games", "labels": path, **confusion.report(), "uncertain": uncertain,
            "errors": errors}


def puzzles_tactic(concept: str, path: str) -> dict:
    """Task H (P16.13). Positives: eval-pool puzzles whose concept is one of the concept's reported concepts;
    negatives: the other eval-pool puzzles. The detector is asked "does the idea exist?": the move played is scored as
    hopeless (cp -1,000,000), which isolates the geometry and the engine verification, as in Task B."""
    _, reported = TACTICS[concept]
    ev, confusion = evaluator(), Confusion()
    worst = MoveEval(cp=-10**6, mate=None, pv=[])
    detect = DETECTORS[concept]
    for row in csv.DictReader(open(path, encoding="utf-8")):
        if row["pool"] != "eval":
            continue
        board = chess.Board(row["playable_fen"])
        null = next(iter(board.legal_moves))  # any move: its score is replaced by `worst`
        ctx = Context(board, 0, null, ev, _actual=worst)
        found = any(f["concept"] in reported for f in detect(ctx))
        confusion.add(found, row["concept"] in reported)
    return {"task": f"{concept}_theme_agreement_on_lichess_eval_pool", "dataset": path, **confusion.report(),
            "caveat": "Lichess themes are machine-generated; this is agreement, not ground truth."}


if __name__ == "__main__":
    mode, path = sys.argv[1], sys.argv[2]
    tasks = {"real-games": real_games, "puzzles": puzzles, "real-games-hanging": real_games_hanging,
             "puzzles-hanging": puzzles_hanging, "real-games-fork": real_games_fork, "puzzles-fork": puzzles_fork}
    for concept in TACTICS:  # P16.13
        tasks[f"real-games-{concept}"] = lambda p, c=concept: real_games_tactic(c, p)
        tasks[f"puzzles-{concept}"] = lambda p, c=concept: puzzles_tactic(c, p)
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

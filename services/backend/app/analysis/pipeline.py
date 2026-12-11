"""Walks one game and produces evidence records for missed knight forks.

Pure logic: no database, no HTTP. The worker handler feeds it a game and an evaluator and saves the output.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import chess

from app.analysis.engine import Evaluator
from app.analysis.forks import knight_fork_candidates
from app.analysis.hanging import find_hanging, hanging_candidate
from app.analysis.verify import VerifiedFork, verify_fork
from app.explain.templates import EXPLANATION_VERSION, explain_fork, explain_hanging

PIPELINE_VERSION = "forks-hanging-v1"


@dataclass
class AnalysisResult:
    findings: list[dict] = field(default_factory=list)
    positions_total: int = 0
    positions_analyzed: int = 0
    complete: bool = True


def san_line(board: chess.Board, line: list[chess.Move]) -> list[str]:
    replay = board.copy()
    out = []
    for move in line:
        out.append(replay.san(move))
        replay.push(move)
    return out


def to_record(board: chess.Board, ply: int, actual: chess.Move, found: VerifiedFork, evaluator: Evaluator) -> dict:
    line_san = san_line(board, found.line)
    targets = [t.to_json() for t in found.candidate.targets]
    actual_san = board.san(actual)
    record = {
        "ply": ply,
        "concept": "knight_fork",
        "kind": "missed_opportunity",
        "fen_before": board.fen(),
        "actual_uci": actual.uci(),
        "actual_san": actual_san,
        "candidate_uci": found.candidate.move.uci(),
        "candidate_san": line_san[0],
        "targets": targets,
        "line_uci": [m.uci() for m in found.line],
        "line_san": line_san,
        "cp_actual": found.actual_eval.cp,
        "cp_candidate": found.cand_eval.cp,
        "mate_candidate": found.cand_eval.mate,
        "material_gain": found.material_gain,
        "engine_limits": evaluator.limits,
        "explanation_version": EXPLANATION_VERSION,
    }
    record["explanation"] = explain_fork(
        ply=ply,
        candidate_san=record["candidate_san"],
        actual_san=actual_san,
        targets=targets,
        line_san=line_san,
        material_gain=found.material_gain,
        mate=found.cand_eval.mate,
        depth=evaluator.limits.get("depth", 0),
    )
    return record


def analyze_game(
    initial_fen: str,
    moves_uci: list[str],
    player_color: str,
    evaluator: Evaluator,
    should_continue: Callable[[int, int], bool] = lambda done, total: True,
    max_candidates: int = 3,
) -> AnalysisResult:
    us = chess.WHITE if player_color == "white" else chess.BLACK
    board = chess.Board(initial_fen)
    result = AnalysisResult()
    result.positions_total = sum(1 for i in range(len(moves_uci)) if (i % 2 == 0) == (board.turn == us))
    previous_key = None
    for ply, uci in enumerate(moves_uci):
        move = chess.Move.from_uci(uci)
        if board.turn == us:
            if not should_continue(result.positions_analyzed, result.positions_total):
                result.complete = False
                break
            candidates = [c for c in knight_fork_candidates(board) if c.move != move][:max_candidates]
            best: VerifiedFork | None = None
            actual_eval = None
            if candidates:
                actual_eval = evaluator.eval_move(board, move)
                for candidate in candidates:
                    found = verify_fork(board, candidate, actual_eval, evaluator)
                    if found and (best is None or found.gap > best.gap):
                        best = found
            if best is not None:
                key = (best.candidate.move.uci(), frozenset(t.square for t in best.candidate.targets))
                # The same unresolved fork on consecutive turns is ONE missed idea, not several.
                if key != previous_key:
                    result.findings.append(to_record(board, ply, move, best, evaluator))
                previous_key = key
            else:
                previous_key = None
            hanging = None
            if hanging_candidate(board, move):
                if actual_eval is None:
                    actual_eval = evaluator.eval_move(board, move)
                hanging = find_hanging(board, move, actual_eval, evaluator.eval_best(board))
            if hanging is not None:
                line_san = san_line(board, hanging.actual_eval.pv)
                piece = chess.piece_name(hanging.piece_type)
                capture_san = board.copy()
                capture_san.push(move)
                capturing_move = capture_san.san(hanging.capture)
                result.findings.append(
                    {
                        "ply": ply,
                        "concept": "hanging_piece",
                        "kind": "left_piece_capturable",
                        "fen_before": board.fen(),
                        "actual_uci": move.uci(),
                        "actual_san": board.san(move),
                        "candidate_uci": hanging.capture.uci(),
                        "candidate_san": capturing_move,
                        "targets": [{"square": chess.square_name(hanging.square), "piece": piece}],
                        "line_uci": [m.uci() for m in hanging.actual_eval.pv],
                        "line_san": line_san,
                        "cp_actual": hanging.actual_eval.cp,
                        "cp_candidate": hanging.best_eval.cp,
                        "mate_candidate": hanging.best_eval.mate,
                        "material_gain": hanging.material_loss,
                        "engine_limits": evaluator.limits,
                        "explanation_version": EXPLANATION_VERSION,
                        "explanation": explain_hanging(
                            ply=ply,
                            piece=piece,
                            square=chess.square_name(hanging.square),
                            capturing_move=capturing_move,
                            material_lost=hanging.material_loss,
                            line_san=line_san,
                        ),
                    }
                )
            result.positions_analyzed += 1
        board.push(move)
    return result

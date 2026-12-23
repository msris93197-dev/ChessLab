"""P16.05: every tactic detector behind one small interface.

A detector looks at ONE position (the board before a move) and the move actually played, and returns finding
records: the same dicts that are stored as tactical_evidence. Two users:
  - pipeline.analyze_game: the cheap whole-game scan (forks and hanging pieces on every move of the player);
  - mistakes.check_mistakes: every detector, but only on the moves the browser scored as mistakes or blunders.
Engine calls are shared through Context, so a position costs each engine search at most once.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import chess

from app.analysis.discovered import discovered_candidates
from app.analysis.engine import Evaluator, MoveEval
from app.analysis.forks import fork_candidates
from app.analysis.hanging import find_hanging, hanging_candidate
from app.analysis.mates import MAX_MATE, MateFinding, allowed_mate, missed_mate
from app.analysis.pins import line_candidates
from app.analysis.verify import LINE_PLIES, MIN_MATERIAL_GAIN, MISS_THRESHOLD_CP, VerifiedFork, line_benefit, verify_fork
from app.config import get_settings
from app.explain.templates import (
    EXPLANATION_VERSION,
    explain_allowed,
    explain_discovered,
    explain_fork,
    explain_hanging,
    explain_line_tactic,
    explain_mate,
)


@dataclass
class Context:
    """One position to examine. board = the position BEFORE `move`; ply = the move's 0-based index."""

    board: chess.Board
    ply: int
    move: chess.Move
    evaluator: Evaluator
    max_candidates: int = 3
    fork_pieces: tuple[chess.PieceType, ...] | None = None  # None = the FORK_PIECES setting (P16.08)
    _actual: MoveEval | None = field(default=None, repr=False)
    _best: MoveEval | None = field(default=None, repr=False)

    def actual_eval(self) -> MoveEval:
        """The engine's score of the move played (searched once, then reused by every detector)."""
        if self._actual is None:
            self._actual = self.evaluator.eval_move(self.board, self.move)
        return self._actual

    def best_eval(self) -> MoveEval:
        """The engine's own best move in this position (searched once)."""
        if self._best is None:
            self._best = self.evaluator.eval_best(self.board)
        return self._best


def san_line(board: chess.Board, line: list[chess.Move]) -> list[str]:
    replay = board.copy()
    out = []
    for move in line:
        out.append(replay.san(move))
        replay.push(move)
    return out


def enabled_fork_pieces() -> tuple[chess.PieceType, ...]:
    """The FORK_PIECES setting as piece types, e.g. "knight,queen" -> (KNIGHT, QUEEN). Unknown names are an error."""
    names = [n.strip().lower() for n in get_settings().fork_pieces.split(",") if n.strip()]
    return tuple(chess.PIECE_NAMES.index(n) for n in names)


def best_fork(ctx: Context) -> VerifiedFork | None:
    """The verified fork (by any piece, P16.07) with the biggest gap, or None. Costs engine calls only if there is a
    candidate; at most max_candidates of them, the most valuable target sets first."""
    pieces = ctx.fork_pieces or enabled_fork_pieces()
    candidates = [c for c in fork_candidates(ctx.board, pieces) if c.move != ctx.move][: ctx.max_candidates]
    best: VerifiedFork | None = None
    for candidate in candidates:
        found = verify_fork(ctx.board, candidate, ctx.actual_eval(), ctx.evaluator)
        if found and (best is None or found.gap > best.gap):
            best = found
    return best


def fork_record(ctx: Context, found: VerifiedFork) -> dict:
    board, ply, actual = ctx.board, ctx.ply, ctx.move
    line_san = san_line(board, found.line)
    targets = [t.to_json() for t in found.candidate.targets]
    actual_san = board.san(actual)
    record = {
        "ply": ply,
        "concept": "fork",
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
        "engine_limits": ctx.evaluator.limits,
        "explanation_version": EXPLANATION_VERSION,
    }
    record["explanation"] = explain_fork(
        ply=ply,
        piece=found.candidate.piece,
        candidate_san=record["candidate_san"],
        actual_san=actual_san,
        targets=targets,
        line_san=line_san,
        material_gain=found.material_gain,
        mate=found.cand_eval.mate,
        depth=ctx.evaluator.limits.get("depth", 0),
    )
    return record


def fork_findings(ctx: Context) -> list[dict]:
    found = best_fork(ctx)
    return [fork_record(ctx, found)] if found else []


def best_line_tactic(ctx: Context, kind: str) -> VerifiedFork | None:
    """P16.09: the verified pin or skewer (`kind`) with the biggest gap. verify_fork works for any candidate that has a
    move and the targets the line must win, so pins and skewers reuse it unchanged."""
    candidates = [c for c in line_candidates(ctx.board) if c.kind == kind and c.move != ctx.move][: ctx.max_candidates]
    best: VerifiedFork | None = None
    for candidate in candidates:
        found = verify_fork(ctx.board, candidate, ctx.actual_eval(), ctx.evaluator)
        if found and (best is None or found.gap > best.gap):
            best = found
    return best


def line_record(ctx: Context, found: VerifiedFork) -> dict:
    board, ply, actual = ctx.board, ctx.ply, ctx.move
    candidate = found.candidate
    line_san = san_line(board, found.line)
    front, back = candidate.front.to_json() | {"role": "front"}, candidate.back.to_json() | {"role": "back"}
    actual_san = board.san(actual)
    record = {
        "ply": ply,
        "concept": candidate.kind,
        "kind": "missed_opportunity",
        "fen_before": board.fen(),
        "actual_uci": actual.uci(),
        "actual_san": actual_san,
        "candidate_uci": candidate.move.uci(),
        "candidate_san": line_san[0],
        "targets": [front, back],
        "line_uci": [m.uci() for m in found.line],
        "line_san": line_san,
        "cp_actual": found.actual_eval.cp,
        "cp_candidate": found.cand_eval.cp,
        "mate_candidate": found.cand_eval.mate,
        "material_gain": found.material_gain,
        "engine_limits": ctx.evaluator.limits,
        "explanation_version": EXPLANATION_VERSION,
    }
    record["explanation"] = explain_line_tactic(
        ply=ply,
        kind=candidate.kind,
        piece=candidate.piece,
        candidate_san=line_san[0],
        actual_san=actual_san,
        front=front,
        back=back,
        line_san=line_san,
        material_gain=found.material_gain,
        mate=found.cand_eval.mate,
        depth=ctx.evaluator.limits.get("depth", 0),
    )
    return record


def pin_findings(ctx: Context) -> list[dict]:
    found = best_line_tactic(ctx, "pin")
    return [line_record(ctx, found)] if found else []


def skewer_findings(ctx: Context) -> list[dict]:
    found = best_line_tactic(ctx, "skewer")
    return [line_record(ctx, found)] if found else []


def mate_record(ctx: Context, found: MateFinding) -> dict:
    """P16.11. missed: candidate = the first mating move, line = the mating line. allowed: candidate = the engine's best
    move (what avoided it), line = the move played and then the opponent's mate, both from the position before."""
    board, ply, actual = ctx.board, ctx.ply, ctx.move
    actual_eval, best_eval = ctx.actual_eval(), ctx.best_eval()
    candidate = found.line[0] if found.kind == "missed" else (best_eval.pv[0] if best_eval.pv else actual)
    line_san = san_line(board, found.line)
    mated = found.final.king(found.final.turn)
    record = {
        "ply": ply,
        "concept": found.concept,
        "kind": "missed_opportunity" if found.kind == "missed" else "allowed_tactic",
        "fen_before": board.fen(),
        "actual_uci": actual.uci(),
        "actual_san": board.san(actual),
        "candidate_uci": candidate.uci(),
        "candidate_san": board.san(candidate),
        "targets": [{"square": chess.square_name(mated), "piece": "king", "role": "mated"}],
        "line_uci": [m.uci() for m in found.line],
        "line_san": line_san,
        "cp_actual": actual_eval.cp,
        "cp_candidate": best_eval.cp,
        "mate_candidate": best_eval.mate,
        "material_gain": 0,
        "engine_limits": ctx.evaluator.limits,
        "explanation_version": EXPLANATION_VERSION,
    }
    record["explanation"] = explain_mate(
        ply=ply,
        kind=found.kind,
        mate_in=found.mate_in,
        back_rank=found.back_rank,
        actual_san=record["actual_san"],
        line_san=line_san,
        depth=ctx.evaluator.limits.get("depth", 0),
    )
    return record


def mate_findings(ctx: Context) -> list[dict]:
    """P16.11: a forced mate in 1 or 2 you missed, and one your move allowed (both can happen on the same move). The
    proof is the engine line, replayed to checkmate on the board (mates.py). Costs no extra search: the two scores are
    the ones every detector shares."""
    actual, best = ctx.actual_eval(), ctx.best_eval()
    found = [missed_mate(ctx.board, ctx.move, actual, best), allowed_mate(ctx.board, ctx.move, actual, best)]
    return [mate_record(ctx, f) for f in found if f is not None]


def best_discovered(ctx: Context) -> VerifiedFork | None:
    """P16.10: the verified discovered attack with the biggest gap (verify_fork again: the line must win one of the
    targets, the discovered one or one the moving piece attacks)."""
    candidates = [c for c in discovered_candidates(ctx.board) if c.move != ctx.move][: ctx.max_candidates]
    best: VerifiedFork | None = None
    for candidate in candidates:
        found = verify_fork(ctx.board, candidate, ctx.actual_eval(), ctx.evaluator)
        if found and (best is None or found.gap > best.gap):
            best = found
    return best


def discovered_record(ctx: Context, found: VerifiedFork) -> dict:
    board, ply, actual = ctx.board, ctx.ply, ctx.move
    candidate = found.candidate
    line_san = san_line(board, found.line)
    discovered = candidate.discovered.to_json() | {"role": "discovered"}
    second = [t.to_json() | {"role": "second"} for t in candidate.second]
    captured = candidate.captured.to_json() | {"role": "captured"} if candidate.captured else None
    actual_san = board.san(actual)
    record = {
        "ply": ply,
        "concept": "discovered_attack",
        "kind": "missed_opportunity",
        "fen_before": board.fen(),
        "actual_uci": actual.uci(),
        "actual_san": actual_san,
        "candidate_uci": candidate.move.uci(),
        "candidate_san": line_san[0],
        "targets": [discovered, *second, *([captured] if captured else [])],
        "line_uci": [m.uci() for m in found.line],
        "line_san": line_san,
        "cp_actual": found.actual_eval.cp,
        "cp_candidate": found.cand_eval.cp,
        "mate_candidate": found.cand_eval.mate,
        "material_gain": found.material_gain,
        "engine_limits": ctx.evaluator.limits,
        "explanation_version": EXPLANATION_VERSION,
    }
    record["explanation"] = explain_discovered(
        ply=ply,
        piece=candidate.piece,
        line_piece=candidate.line_piece,
        line_square=chess.square_name(candidate.line_square),
        candidate_san=line_san[0],
        actual_san=actual_san,
        discovered=discovered,
        second=second,
        captured=captured,
        line_san=line_san,
        material_gain=found.material_gain,
        mate=found.cand_eval.mate,
        depth=ctx.evaluator.limits.get("depth", 0),
    )
    return record


def discovered_findings(ctx: Context) -> list[dict]:
    found = best_discovered(ctx)
    return [discovered_record(ctx, found)] if found else []


# P16.12: the opponent's side. Each entry lists the opponent's candidates in the position after your move, with the
# same geometry as the missed detectors (it works for whichever side is to move).
ALLOWED_GEOMETRY: dict[str, Callable[[Context, chess.Board], list]] = {
    "fork": lambda ctx, after: fork_candidates(after, ctx.fork_pieces or enabled_fork_pieces()),
    "pin": lambda ctx, after: [c for c in line_candidates(after) if c.kind == "pin"],
    "skewer": lambda ctx, after: [c for c in line_candidates(after) if c.kind == "skewer"],
    "discovered_attack": lambda ctx, after: discovered_candidates(after),
}


def disabled_concepts() -> set[str]:
    """P16.13: the DISABLED_DETECTORS setting, e.g. {"skewer"}."""
    return {name.strip() for name in get_settings().disabled_detectors.split(",") if name.strip()}


def allowed_findings(ctx: Context) -> list[dict]:
    """P16.12: a tactic your move ALLOWED. No extra engine search: the engine's line for the move you played already
    holds the opponent's best reply. If that reply is a fork, pin, skewer or discovered attack (the same geometry as
    above, for the opponent) and the line wins one of its targets by at least MIN_MATERIAL_GAIN, and your move scored
    at least MISS_THRESHOLD_CP worse than the best move, your move allowed it. Mates in 1 or 2 are mate_findings'."""
    actual, best = ctx.actual_eval(), ctx.best_eval()
    if best.cp - actual.cp < MISS_THRESHOLD_CP:
        return []  # your move was about as good as the best one: whatever follows, it did not allow much
    if actual.mate is not None and -MAX_MATE <= actual.mate < 0:
        return []  # an allowed mate in 1 or 2: reported by mate_findings
    line = actual.pv[: LINE_PLIES + 1]
    if len(line) < 2 or line[0] != ctx.move:
        return []
    after = ctx.board.copy()
    after.push(ctx.move)
    reply = line[1]
    off = disabled_concepts()
    for concept, geometry in ALLOWED_GEOMETRY.items():
        if concept in off:
            continue
        candidate = next((c for c in geometry(ctx, after) if c.move == reply), None)
        if candidate is None:
            continue
        benefit = line_benefit(after, candidate, line[1:])
        if benefit is None:
            return []  # the engine line is not legal: bad data
        captured, gain = benefit
        mates = actual.mate is not None and actual.mate < 0  # a longer forced mate for the opponent
        if mates or (captured and gain >= MIN_MATERIAL_GAIN):
            return [allowed_record(ctx, concept, candidate, line, gain)]
    return []


def allowed_record(ctx: Context, concept: str, candidate, line: list[chess.Move], gain: int) -> dict:
    """fen_before, actual and candidate are about YOUR move (candidate = the engine's best move, which avoided it);
    line = your move and then the opponent's line; targets = your pieces the tactic aims at."""
    board, ply, actual = ctx.board, ctx.ply, ctx.move
    actual_eval, best_eval = ctx.actual_eval(), ctx.best_eval()
    best = best_eval.pv[0] if best_eval.pv else actual
    line_san = san_line(board, line)
    after = board.copy()
    after.push(actual)
    targets = [t.to_json() for t in candidate.targets]
    record = {
        "ply": ply,
        "concept": concept,
        "kind": "allowed_tactic",
        "fen_before": board.fen(),
        "actual_uci": actual.uci(),
        "actual_san": line_san[0],
        "candidate_uci": best.uci(),
        "candidate_san": board.san(best),
        "targets": targets,
        "line_uci": [m.uci() for m in line],
        "line_san": line_san,
        "cp_actual": actual_eval.cp,
        "cp_candidate": best_eval.cp,
        "mate_candidate": best_eval.mate,
        "material_gain": gain,
        "engine_limits": ctx.evaluator.limits,
        "explanation_version": EXPLANATION_VERSION,
    }
    record["explanation"] = explain_allowed(
        ply=ply,
        concept=concept,
        piece=chess.piece_name(after.piece_type_at(line[1].from_square)),
        actual_san=line_san[0],
        reply_san=line_san[1],
        best_san=record["candidate_san"],
        targets=targets,
        line_san=line_san,
        material_gain=gain,
        mate=-actual_eval.mate if actual_eval.mate is not None else None,
        depth=ctx.evaluator.limits.get("depth", 0),
    )
    return record


def hanging_findings(ctx: Context) -> list[dict]:
    if not hanging_candidate(ctx.board, ctx.move):
        return []
    hanging = find_hanging(ctx.board, ctx.move, ctx.actual_eval(), ctx.best_eval())
    if hanging is None:
        return []
    board, move, ply = ctx.board, ctx.move, ctx.ply
    line_san = san_line(board, hanging.actual_eval.pv)
    piece = chess.piece_name(hanging.piece_type)
    after = board.copy()
    after.push(move)
    capturing_move = after.san(hanging.capture)
    return [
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
            "engine_limits": ctx.evaluator.limits,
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
    ]


Detector = Callable[[Context], list[dict]]

# Every shipped detector, in the order a mistake is labelled when several match (the first one names it).
# P16.07 to P16.12 add entries here; a detector that misses the ADR 0007 shipping bar is simply left out.
DETECTORS: dict[str, Detector] = {
    "mate": mate_findings,  # P16.11, first: a missed or allowed mate outweighs any material (concept mate or back_rank_mate)
    "fork": fork_findings,
    "pin": pin_findings,  # P16.09
    "skewer": skewer_findings,  # P16.09
    "discovered_attack": discovered_findings,  # P16.10
    "allowed": allowed_findings,  # P16.12: reports fork, pin, skewer or discovered_attack with kind allowed_tactic
    "hanging_piece": hanging_findings,
}


def detect_all(ctx: Context, detectors: dict[str, Detector] | None = None) -> list[dict]:
    """Runs every detector on one position and returns all verified findings. Detectors switched off with
    DISABLED_DETECTORS (P16.13) are skipped; 'mate' also covers back_rank_mate."""
    off = disabled_concepts()
    findings: list[dict] = []
    for name, detect in (detectors or DETECTORS).items():
        if name not in off:
            findings.extend(f for f in detect(ctx) if f["concept"] not in off)
    return findings

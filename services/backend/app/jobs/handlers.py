"""Job handlers. Each one must be IDEMPOTENT: running it twice gives the same final state."""

import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from types import ModuleType

import chess
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.analysis.engine import EngineUnavailable, StockfishEvaluator
from app.analysis.mistakes import check_mistakes, mate_plies
from app.analysis.pipeline import PIPELINE_VERSION, analyze_game
from app.config import get_settings
from app.db import SessionLocal
from app.domain.pgn import PgnError, parse_single
from app.importers import chesscom, lichess
from app.jobs.queue import Cancelled, ClaimedJob, PermanentError, RetryableError, enqueue, heartbeat
from app.models import AnalysisRun, Game, ImportRun, MoveEval, TacticalEvidence

_evaluator: StockfishEvaluator | None = None


def evaluator() -> StockfishEvaluator:
    """One engine process per worker, created on first use."""
    global _evaluator
    if _evaluator is None:
        s = get_settings()
        _evaluator = StockfishEvaluator(s.stockfish_path, s.engine_threads, s.engine_hash_mb, s.analysis_depth, s.analysis_time_s)
    return _evaluator


class Throttled:
    """Calls heartbeat at most every `every_s` seconds; raises Cancelled when the user cancels."""

    def __init__(self, job: ClaimedJob, every_s: float = 3.0):
        self.job, self.every_s, self.last = job, every_s, 0.0

    def __call__(self, progress: dict) -> None:
        now = time.monotonic()
        if now - self.last >= self.every_s:
            self.last = now
            if heartbeat(self.job, progress):
                raise Cancelled()


def get_or_create_run(db, game_id: uuid.UUID) -> AnalysisRun:
    """The game's run for the current pipeline version. P16.05: two jobs (the scan and the mistake check) can
    create it at the same moment, so insert with ON CONFLICT DO NOTHING instead of a plain add."""
    db.execute(
        pg_insert(AnalysisRun)
        .values(id=uuid.uuid4(), game_id=game_id, pipeline_version=PIPELINE_VERSION, state="running", limits={})
        .on_conflict_do_nothing(constraint="uq_analysis_version")
    )
    db.commit()
    return db.scalar(select(AnalysisRun).where(AnalysisRun.game_id == game_id, AnalysisRun.pipeline_version == PIPELINE_VERSION))


def save_findings(db, run_id: uuid.UUID, game_id: uuid.UUID, findings: list[dict], origin: str) -> None:
    """Replace this origin's findings (a retried job must not duplicate them). If the other job already stored the
    same concept at the same ply, keep that one (ON CONFLICT DO NOTHING on uq_evidence_ply)."""
    db.execute(delete(TacticalEvidence).where(TacticalEvidence.analysis_run_id == run_id, TacticalEvidence.origin == origin))
    for record in findings:
        db.execute(
            pg_insert(TacticalEvidence)
            .values(id=uuid.uuid4(), analysis_run_id=run_id, game_id=game_id, origin=origin, **record)
            .on_conflict_do_nothing(constraint="uq_evidence_ply")
        )


def handle_analyze_game(job: ClaimedJob) -> dict:
    game_id = uuid.UUID(job.payload["game_id"])
    with SessionLocal() as db:
        game = db.get(Game, game_id)
        if game is None:
            return {"skipped": "game_deleted"}
        run = db.scalar(
            select(AnalysisRun).where(AnalysisRun.game_id == game_id, AnalysisRun.pipeline_version == PIPELINE_VERSION)
        )
        if run is not None and run.state in ("succeeded", "partial"):
            return {"skipped": "already_analyzed", "analysis_run_id": str(run.id)}  # idempotent
        if run is None:
            run = get_or_create_run(db, game_id)
        try:
            parsed = parse_single(game.pgn)
        except PgnError as exc:
            raise PermanentError("INVALID_PGN", str(exc)) from exc
        run_id, player_color = run.id, game.player_color

    beat = Throttled(job)
    ev = evaluator()

    def should_continue(done: int, total: int) -> bool:
        beat({"positions_analyzed": done, "positions_total": total})
        return True

    start = time.monotonic()  # P16.16: engine time, read back from jobs.result (OPERATIONS.md)
    try:
        result = analyze_game(
            parsed.initial_fen, parsed.moves_uci, player_color, ev, should_continue, get_settings().max_candidates_per_position
        )
    except EngineUnavailable as exc:
        raise RetryableError("ENGINE_UNAVAILABLE", str(exc)) from exc

    with SessionLocal() as db:
        # Replace, don't append: a retried job must not duplicate evidence. Only the scan's own rows (P16.05).
        save_findings(db, run_id, game_id, result.findings, origin="scan")
        db.execute(
            update(AnalysisRun)
            .where(AnalysisRun.id == run_id)
            .values(
                state="succeeded" if result.complete else "partial",
                engine_name=ev.name,
                limits=ev.limits,
                positions_total=result.positions_total,
                positions_analyzed=result.positions_analyzed,
                finished_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    seconds = round(time.monotonic() - start, 1)
    return {"analysis_run_id": str(run_id), "findings": len(result.findings), "seconds": seconds}


def handle_check_mistakes(job: ClaimedJob) -> dict:
    """P16.05: queued when the browser saves move scores. Names the verified tactic behind each of the player's
    mistakes and blunders; stores the findings as normal evidence and the label on the move_evals row."""
    game_id = uuid.UUID(job.payload["game_id"])
    settings = get_settings()
    with SessionLocal() as db:
        game = db.get(Game, game_id)
        if game is None:
            return {"skipped": "game_deleted"}
        rows = list(db.scalars(select(MoveEval).where(MoveEval.game_id == game_id)))
        classes = {r.ply: r.move_class for r in rows}
        # P16.11: moves where the browser saw a mate in 1 or 2 missed or allowed are checked whatever their class.
        white_starts = chess.Board(game.initial_fen).turn == chess.WHITE
        mates = mate_plies({r.ply: (r.mate_before, r.mate_after) for r in rows}, white_starts)
        if not classes:
            return {"skipped": "no_move_scores"}
        try:
            parsed = parse_single(game.pgn)
        except PgnError as exc:
            raise PermanentError("INVALID_PGN", str(exc)) from exc
        run = get_or_create_run(db, game_id)
        if run.state == "running":
            # Make sure the whole-game scan also runs for this version (a no-op if it is already queued or done).
            enqueue(
                db,
                kind="analyze_game",
                payload={"game_id": str(game_id)},
                owner_id=game.owner_id,
                priority=10,
                dedupe_key=f"analyze:{game_id}:{PIPELINE_VERSION}",
            )  # 10 = interactive
            db.commit()
        run_id, player_color = run.id, game.player_color

    beat = Throttled(job)

    def should_continue(done: int, total: int) -> bool:
        beat({"mistakes_checked": done, "mistakes_total": total})
        return True

    start = time.monotonic()  # P16.16
    try:
        result = check_mistakes(
            parsed.initial_fen,
            parsed.moves_uci,
            player_color,
            classes,
            evaluator(),
            settings.max_mistakes_checked,
            settings.max_candidates_per_position,
            should_continue=should_continue,
            mates=mates,
        )
    except EngineUnavailable as exc:
        raise RetryableError("ENGINE_UNAVAILABLE", str(exc)) from exc

    with SessionLocal() as db:
        save_findings(db, run_id, game_id, result.findings, origin="mistake")
        # Mistakes over the budget are marked checked too, without a tactic, so the review stops waiting for them.
        labels = result.labels | dict.fromkeys(result.skipped)
        for ply, concept in labels.items():
            db.execute(
                update(MoveEval).where(MoveEval.game_id == game_id, MoveEval.ply == ply).values(checked=True, tactic=concept)
            )
        db.commit()
    named = sum(1 for c in result.labels.values() if c)
    seconds = round(time.monotonic() - start, 1)
    return {
        "checked": len(result.labels),
        "named": named,
        "skipped": len(result.skipped),
        "findings": len(result.findings),
        "seconds": seconds,
    }


def import_games(job: ClaimedJob, source: str, provider: ModuleType) -> dict:
    """Shared by every game site. `provider` is an importer module with fetch_raw() and normalize()."""
    import_id = uuid.UUID(job.payload["import_id"])
    with SessionLocal() as db:
        run = db.get(ImportRun, import_id)
        if run is None:
            return {"skipped": "import_deleted"}
        username, limit, owner_id = run.username, run.target_limit, run.owner_id
        run.state = "running"
        db.commit()

    beat = Throttled(job)
    fetched = eligible = excluded = 0
    with SessionLocal() as db:
        for raw in provider.fetch_raw(username, limit, get_settings().provider_user_agent):
            fetched += 1
            game = provider.normalize(raw, username)
            parsed = None
            if game is not None and game.player_color is not None:
                try:
                    parsed = parse_single(game.pgn)
                except PgnError:
                    parsed = None
            if parsed is None:
                excluded += 1
            else:
                eligible += 1
                game_id = db.scalar(
                    pg_insert(Game)
                    .values(
                        id=uuid.uuid4(),
                        owner_id=owner_id,
                        import_id=import_id,
                        source=source,
                        source_game_id=game.source_game_id,
                        player_color=game.player_color,
                        white_name=parsed.white,
                        black_name=parsed.black,
                        result=parsed.result,
                        pgn=parsed.pgn,
                        initial_fen=parsed.initial_fen,
                        ply_count=parsed.ply_count,
                        time_control=game.time_control,
                        played_at=game.played_at,
                    )
                    .on_conflict_do_nothing(constraint="uq_game_source")
                    .returning(Game.id)
                )
                if game_id is not None:  # None = we already had this game (re-import or retry)
                    enqueue(
                        db,
                        kind="analyze_game",
                        payload={"game_id": str(game_id)},
                        owner_id=owner_id,
                        priority=0,
                        dedupe_key=f"analyze:{game_id}:{PIPELINE_VERSION}",
                    )
            if fetched % 10 == 0:
                db.execute(
                    update(ImportRun)
                    .where(ImportRun.id == import_id)
                    .values(fetched=fetched, eligible=eligible, excluded=excluded)
                )
                db.commit()  # analysis of the first games can start while we keep downloading
                beat({"fetched": fetched})
        db.execute(
            update(ImportRun)
            .where(ImportRun.id == import_id)
            .values(fetched=fetched, eligible=eligible, excluded=excluded, state="succeeded")
        )
        db.commit()
    return {"fetched": fetched, "eligible": eligible, "excluded": excluded}


def handle_import_lichess(job: ClaimedJob) -> dict:
    return import_games(job, "lichess", lichess)


def handle_import_chesscom(job: ClaimedJob) -> dict:
    return import_games(job, "chesscom", chesscom)


def set_import_state(job: ClaimedJob, state: str, code: str | None = None) -> None:
    """Keeps the user-facing ImportRun in step with its job when the job fails or is cancelled."""
    import_id = job.payload.get("import_id")
    if not import_id:
        return
    with SessionLocal() as db:
        db.execute(update(ImportRun).where(ImportRun.id == uuid.UUID(import_id)).values(state=state, error_code=code))
        db.commit()


HANDLERS: dict[str, Callable[[ClaimedJob], dict]] = {
    "analyze_game": handle_analyze_game,
    "check_mistakes": handle_check_mistakes,
    "import_lichess": handle_import_lichess,
    "import_chesscom": handle_import_chesscom,
}

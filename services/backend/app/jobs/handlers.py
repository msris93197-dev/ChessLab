"""Job handlers. Each one must be IDEMPOTENT: running it twice gives the same final state."""

import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from types import ModuleType

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.analysis.engine import EngineUnavailable, StockfishEvaluator
from app.analysis.pipeline import PIPELINE_VERSION, analyze_game
from app.config import get_settings
from app.db import SessionLocal
from app.domain.pgn import PgnError, parse_single
from app.importers import chesscom, lichess
from app.jobs.queue import Cancelled, ClaimedJob, PermanentError, RetryableError, enqueue, heartbeat
from app.models import AnalysisRun, Game, ImportRun, TacticalEvidence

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
            run = AnalysisRun(game_id=game_id, pipeline_version=PIPELINE_VERSION)
            db.add(run)
            db.commit()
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

    try:
        result = analyze_game(
            parsed.initial_fen, parsed.moves_uci, player_color, ev, should_continue, get_settings().max_candidates_per_position
        )
    except EngineUnavailable as exc:
        raise RetryableError("ENGINE_UNAVAILABLE", str(exc)) from exc

    with SessionLocal() as db:
        # Replace, don't append: a retried job must not duplicate evidence.
        db.execute(delete(TacticalEvidence).where(TacticalEvidence.analysis_run_id == run_id))
        for record in result.findings:
            db.add(TacticalEvidence(analysis_run_id=run_id, game_id=game_id, **record))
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
    return {"analysis_run_id": str(run_id), "findings": len(result.findings)}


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
    "import_lichess": handle_import_lichess,
    "import_chesscom": handle_import_chesscom,
}

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.analysis.pipeline import PIPELINE_VERSION
from app.api.games import enqueue_analysis
from app.config import get_settings
from app.db import get_db
from app.domain.pgn import iter_games, player_color_for
from app.errors import ApiError
from app.jobs.queue import enqueue
from app.models import AnalysisRun, Game, ImportRun, Visitor
from app.security import current_visitor

router = APIRouter(prefix="/v1/imports", tags=["imports"])
USERNAME = r"^[A-Za-z0-9_-]{2,30}$"


class ImportIn(BaseModel):
    provider: Literal["lichess"]  # add "chesscom" in stretch phase S1
    username: str = Field(pattern=USERNAME)
    max_games: int = Field(default=50, ge=1, le=200)


class ImportOut(BaseModel):
    id: uuid.UUID
    provider: str
    username: str | None
    state: str
    target_limit: int
    fetched: int
    eligible: int
    excluded: int
    analyzed: int
    error_code: str | None
    job_id: int | None


class PgnUploadOut(BaseModel):
    import_id: uuid.UUID
    accepted: int
    duplicates: int
    errors: list[dict]


def _out(db: Session, run: ImportRun) -> ImportOut:
    analyzed = (
        db.scalar(
            select(func.count())
            .select_from(AnalysisRun)
            .join(Game, Game.id == AnalysisRun.game_id)
            .where(
                Game.import_id == run.id,
                AnalysisRun.pipeline_version == PIPELINE_VERSION,
                AnalysisRun.state.in_(("succeeded", "partial")),
            )
        )
        or 0
    )
    return ImportOut(
        id=run.id,
        provider=run.provider,
        username=run.username,
        state=run.state,
        target_limit=run.target_limit,
        fetched=run.fetched,
        eligible=run.eligible,
        excluded=run.excluded,
        analyzed=analyzed,
        error_code=run.error_code,
        job_id=run.job_id,
    )


@router.post("", response_model=ImportOut, status_code=202)
def start_import(body: ImportIn, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> ImportOut:
    active = db.scalar(
        select(func.count())
        .select_from(ImportRun)
        .where(ImportRun.owner_id == visitor.id, ImportRun.state.in_(("queued", "running")))
    )
    if active:
        raise ApiError(429, "IMPORT_RATE_LIMITED", "You already have an import in progress.")
    run = ImportRun(
        owner_id=visitor.id,
        provider=body.provider,
        username=body.username,
        target_limit=min(body.max_games, get_settings().max_import_games),
    )
    db.add(run)
    db.flush()  # assigns run.id without committing
    run.job_id = enqueue(
        db, kind=f"import_{body.provider}", payload={"import_id": str(run.id)}, owner_id=visitor.id, priority=0, max_attempts=4
    )
    db.commit()
    return _out(db, run)


@router.post("/pgn", response_model=PgnUploadOut, status_code=202)
async def upload_pgn(
    file: UploadFile,
    player_name: str | None = Form(default=None, max_length=40),
    player_color: Literal["white", "black", "auto"] = Form(default="auto"),
    visitor: Visitor = Depends(current_visitor),
    db: Session = Depends(get_db),
) -> PgnUploadOut:
    settings = get_settings()
    raw = await file.read(settings.max_pgn_bytes + 1)
    if len(raw) > settings.max_pgn_bytes:
        raise ApiError(413, "UPLOAD_TOO_LARGE", f"PGN files are limited to {settings.max_pgn_bytes // 1_000_000} MB.")
    text = raw.decode("utf-8", errors="replace")
    run = ImportRun(owner_id=visitor.id, provider="pgn", username=None, target_limit=settings.max_import_games, state="running")
    db.add(run)
    db.flush()
    accepted = duplicates = 0
    errors: list[dict] = []
    for index, parsed, error in iter_games(text, settings.max_import_games):
        if parsed is None:
            errors.append({"game": index + 1, "error": error})
            continue
        color = player_color_for(parsed, player_name) or (None if player_color == "auto" else player_color)
        if color is None:
            errors.append({"game": index + 1, "error": "Could not tell which side you played. Choose a colour."})
            continue
        game_id = db.scalar(
            pg_insert(Game)
            .values(
                id=uuid.uuid4(),
                owner_id=visitor.id,
                import_id=run.id,
                source="pgn",
                source_game_id=parsed.fingerprint,
                player_color=color,
                white_name=parsed.white,
                black_name=parsed.black,
                result=parsed.result,
                pgn=parsed.pgn,
                initial_fen=parsed.initial_fen,
                ply_count=parsed.ply_count,
            )
            .on_conflict_do_nothing(constraint="uq_game_source")
            .returning(Game.id)
        )
        if game_id is None:
            duplicates += 1
            continue
        accepted += 1
        enqueue_analysis(db, game_id, visitor.id, priority=0)
    run.fetched = accepted + duplicates + len(errors)
    run.eligible, run.excluded, run.state = accepted, len(errors), "succeeded"
    db.commit()
    return PgnUploadOut(import_id=run.id, accepted=accepted, duplicates=duplicates, errors=errors[:50])


@router.get("/{import_id}", response_model=ImportOut)
def read_import(import_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> ImportOut:
    run = db.get(ImportRun, import_id)
    if run is None or run.owner_id != visitor.id:
        raise ApiError(404, "IMPORT_NOT_FOUND", "Import not found.")
    return _out(db, run)

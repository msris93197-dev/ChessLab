import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.analysis.pipeline import PIPELINE_VERSION
from app.db import get_db
from app.domain.pgn import PgnError, parse_single
from app.errors import ApiError
from app.jobs.queue import enqueue
from app.models import AnalysisRun, Game, MoveEval, Visitor
from app.security import current_visitor

router = APIRouter(prefix="/v1/games", tags=["games"])

INTERACTIVE_PRIORITY = 10  # a game the visitor just finished beats a 200-game background import


class PlayedGameIn(BaseModel):
    pgn: str = Field(min_length=10, max_length=60_000)
    player_color: Literal["white", "black"]
    engine_label: str = Field(default="stockfish-wasm", max_length=40)


class GameCreated(BaseModel):
    game_id: uuid.UUID
    analysis_job_id: int


class GameSummary(BaseModel):
    id: uuid.UUID
    source: str
    player_color: str
    white_name: str
    black_name: str
    result: str
    ply_count: int
    played_at: datetime | None
    created_at: datetime
    analysis_state: str | None
    moves_scored: bool = False  # P16.06: the browser's move scores are stored (move_evals)


class GameDetail(GameSummary):
    pgn: str
    initial_fen: str


def get_owned_game(db: Session, game_id: uuid.UUID, visitor: Visitor) -> Game:
    """404 (not 403) for other people's games, so ids of private data are not confirmed to exist."""
    game = db.get(Game, game_id)
    if game is None or game.owner_id != visitor.id:
        raise ApiError(404, "GAME_NOT_FOUND", "Game not found.")
    return game


def analysis_state(db: Session, game_id: uuid.UUID) -> str | None:
    return db.scalar(
        select(AnalysisRun.state).where(AnalysisRun.game_id == game_id, AnalysisRun.pipeline_version == PIPELINE_VERSION)
    )


def scored_ids(db: Session, game_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """P16.06: which of these games have move scores. Every scored game has a row for ply 0."""
    if not game_ids:
        return set()
    return set(db.scalars(select(MoveEval.game_id).where(MoveEval.game_id.in_(game_ids), MoveEval.ply == 0)))


def enqueue_analysis(db: Session, game_id: uuid.UUID, owner_id: uuid.UUID, priority: int) -> int:
    return enqueue(
        db,
        kind="analyze_game",
        payload={"game_id": str(game_id)},
        owner_id=owner_id,
        priority=priority,
        dedupe_key=f"analyze:{game_id}:{PIPELINE_VERSION}",
    )


@router.post("", response_model=GameCreated, status_code=201)
def save_played_game(
    body: PlayedGameIn, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)
) -> GameCreated:
    """The browser played the game; the server re-validates every move before trusting it."""
    try:
        parsed = parse_single(body.pgn)
    except PgnError as exc:
        raise ApiError(422, "INVALID_PGN", str(exc)) from exc
    game_id = db.scalar(
        pg_insert(Game)
        .values(
            id=uuid.uuid4(),
            owner_id=visitor.id,
            source="played",
            source_game_id=parsed.fingerprint,
            player_color=body.player_color,
            white_name=parsed.white,
            black_name=parsed.black,
            result=parsed.result,
            pgn=parsed.pgn,
            initial_fen=parsed.initial_fen,
            ply_count=parsed.ply_count,
            engine_label=body.engine_label,
        )
        .on_conflict_do_nothing(constraint="uq_game_source")
        .returning(Game.id)
    )
    if game_id is None:  # same game submitted twice (double click, retry): reuse it
        game_id = db.scalar(
            select(Game.id).where(Game.owner_id == visitor.id, Game.source == "played", Game.source_game_id == parsed.fingerprint)
        )
    job_id = enqueue_analysis(db, game_id, visitor.id, INTERACTIVE_PRIORITY)
    db.commit()  # game row and job row become visible together, or not at all
    return GameCreated(game_id=game_id, analysis_job_id=job_id)


@router.get("", response_model=list[GameSummary])
def list_games(visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> list[GameSummary]:
    games = list(db.scalars(select(Game).where(Game.owner_id == visitor.id).order_by(Game.created_at.desc()).limit(300)))
    scored = scored_ids(db, [g.id for g in games])
    return [GameSummary(**_summary(g), analysis_state=analysis_state(db, g.id), moves_scored=g.id in scored) for g in games]


@router.get("/{game_id}", response_model=GameDetail)
def read_game(game_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> GameDetail:
    game = get_owned_game(db, game_id, visitor)
    return GameDetail(
        **_summary(game),
        analysis_state=analysis_state(db, game.id),
        moves_scored=bool(scored_ids(db, [game.id])),
        pgn=game.pgn,
        initial_fen=game.initial_fen,
    )


@router.post("/{game_id}/analysis", response_model=GameCreated, status_code=202)
def request_analysis(
    game_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)
) -> GameCreated:
    game = get_owned_game(db, game_id, visitor)
    job_id = enqueue_analysis(db, game.id, visitor.id, INTERACTIVE_PRIORITY)
    db.commit()
    return GameCreated(game_id=game.id, analysis_job_id=job_id)


def _summary(g: Game) -> dict:
    return dict(
        id=g.id,
        source=g.source,
        player_color=g.player_color,
        white_name=g.white_name,
        black_name=g.black_name,
        result=g.result,
        ply_count=g.ply_count,
        played_at=g.played_at,
        created_at=g.created_at,
    )

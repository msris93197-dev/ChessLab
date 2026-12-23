"""P16.03 (ADR 0007): the browser's score for every move of a game.

Browser data is untrusted input. It is accepted only if it fits the stored game exactly: one entry per ply, every
best move legal in its position, bounded scores, mate 0 exactly on checkmate, and each move's "after" score equal
to the next move's "before" score. The server then computes the move classes and the accuracy itself, so the rules
live in one place (app/analysis/move_classes.py). These scores only label the owner's own private data; named
findings still come from the server's engine: P16.05 queues a check_mistakes job that looks for a verified tactic
behind each of the player's mistakes and blunders.
"""

import uuid
from typing import Literal

import chess
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.analysis.mistakes import mate_plies
from app.analysis.move_classes import Score, classify_move, game_accuracy
from app.api.games import get_owned_game
from app.db import get_db
from app.domain.pgn import MAX_PLIES, parse_single
from app.errors import ApiError
from app.jobs.queue import enqueue
from app.models import Game, MoveEval, Visitor
from app.ratelimit import limit
from app.security import current_visitor

router = APIRouter(prefix="/v1/games", tags=["games"])

MAX_BODY_BYTES = 200_000  # 400 plies of scores are about 60 KB
MAX_CP = 10_000
MAX_MATE = 250


class ScoreIO(BaseModel):
    """From White's point of view: exactly one of cp and mate. mate 0 = the side to move is checkmated."""

    model_config = ConfigDict(extra="forbid")
    cp: int | None = Field(default=None, ge=-MAX_CP, le=MAX_CP)
    mate: int | None = Field(default=None, ge=-MAX_MATE, le=MAX_MATE)

    @model_validator(mode="after")
    def one_of(self) -> "ScoreIO":
        if (self.cp is None) == (self.mate is None):
            raise ValueError("give exactly one of cp and mate")
        return self

    def score(self) -> Score:
        return Score(cp=self.cp, mate=self.mate)


class SearchLimit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    depth: int = Field(ge=1, le=40)


class PlyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ply: int = Field(ge=0, lt=MAX_PLIES)
    before: ScoreIO
    after: ScoreIO
    best_uci: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")


class MoveEvalsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    engine: str = Field(min_length=1, max_length=80)
    search_limit: SearchLimit
    plies: list[PlyIn] = Field(min_length=1, max_length=MAX_PLIES)


class PlyOut(BaseModel):
    ply: int
    color: Literal["white", "black"]
    san: str
    uci: str
    before: ScoreIO
    after: ScoreIO
    best_uci: str
    best_score: ScoreIO  # the best move's score is the score of the position before
    move_class: Literal["inaccuracy", "mistake", "blunder"] | None = Field(serialization_alias="class")
    checked: bool  # P16.05: the server has looked for a named tactic behind this move
    tactic: str | None  # the verified concept (e.g. fork), or None


class Accuracy(BaseModel):
    white: float | None
    black: float | None


class Coverage(BaseModel):
    """P16.05: the player's mistakes and blunders, how many the server has checked, and how many got a name."""

    mistakes: int
    checked: int
    named: int


class MoveEvalsOut(BaseModel):
    engine: str
    search_limit: dict
    source: str
    plies: list[PlyOut]
    accuracy: Accuracy
    coverage: Coverage


def body_limit(request: Request) -> None:
    size = request.headers.get("content-length")
    if size is not None and size.isdigit() and int(size) > MAX_BODY_BYTES:
        raise ApiError(413, "BODY_TOO_LARGE", f"Move scores are limited to {MAX_BODY_BYTES // 1000} KB.")


def _invalid(message: str) -> ApiError:
    return ApiError(422, "INVALID_MOVE_EVALS", message)


def _replay(game: Game) -> tuple[chess.Board, list[chess.Move]]:
    parsed = parse_single(game.pgn)  # stored games were validated on the way in
    return chess.Board(parsed.initial_fen), [chess.Move.from_uci(u) for u in parsed.moves_uci]


def board_white_starts(game: Game) -> bool:
    return chess.Board(game.initial_fen).turn == chess.WHITE


def _score_io(cp: int | None, mate: int | None) -> ScoreIO:
    return ScoreIO(cp=cp, mate=mate)


def _response(game: Game, rows: list[MoveEval]) -> MoveEvalsOut:
    board, moves = _replay(game)
    white_starts = board.turn == chess.WHITE
    plies: list[PlyOut] = []
    for row, move in zip(rows, moves, strict=True):
        before = _score_io(row.cp_before, row.mate_before)
        plies.append(
            PlyOut(
                ply=row.ply,
                color="white" if board.turn == chess.WHITE else "black",
                san=board.san(move),
                uci=move.uci(),
                before=before,
                after=_score_io(row.cp_after, row.mate_after),
                best_uci=row.best_uci,
                best_score=before,
                move_class=row.move_class,
                checked=bool(row.checked),
                tactic=row.tactic,
            )
        )
        board.push(move)
    scores = [plies[0].before.score()] + [p.after.score() for p in plies]
    mistakes = [p for p in plies if p.color == game.player_color and p.move_class in ("mistake", "blunder")]
    return MoveEvalsOut(
        engine=rows[0].engine,
        search_limit=rows[0].search_limit,
        source=rows[0].source,
        plies=plies,
        accuracy=Accuracy(**game_accuracy(scores, white_starts)),
        coverage=Coverage(
            mistakes=len(mistakes),
            checked=sum(1 for p in mistakes if p.checked),
            named=sum(1 for p in mistakes if p.tactic),
        ),
    )


@router.put(
    "/{game_id}/move-evals",
    response_model=MoveEvalsOut,
    dependencies=[Depends(body_limit), Depends(limit("move-evals", max_calls=30, per_seconds=60))],
)
def save_move_evals(
    game_id: uuid.UUID,
    body: MoveEvalsIn,
    background: bool = False,
    visitor: Visitor = Depends(current_visitor),
    db: Session = Depends(get_db),
) -> MoveEvalsOut:
    """background=true (P16.06, "Analyse all in this browser"): nobody is looking at this game right now, so its mistake
    check waits behind interactive work, like an import (priority 0 instead of 10)."""

    game = get_owned_game(db, game_id, visitor)  # 404 for anybody else's game
    if [p.ply for p in body.plies] != list(range(game.ply_count)):
        raise _invalid(f"Expected one entry for each of the game's {game.ply_count} moves, in order (ply 0 first).")

    board, moves = _replay(game)
    rows: list[MoveEval] = []
    for entry, move in zip(body.plies, moves, strict=True):
        n = entry.ply + 1
        if entry.before.mate == 0:
            raise _invalid(f"Move {n}: the position before a move cannot be checkmate.")
        try:
            best = chess.Move.from_uci(entry.best_uci)
        except ValueError:
            best = None
        if best is None or best not in board.legal_moves:
            raise _invalid(f"Move {n}: best move {entry.best_uci} is not legal in that position.")
        if entry.ply + 1 < len(body.plies) and entry.after != body.plies[entry.ply + 1].before:
            raise _invalid(f"Move {n}: the score after it differs from the score before the next move.")
        mover_white = board.turn == chess.WHITE
        board.push(move)
        if board.is_checkmate() != (entry.after.mate == 0):
            raise _invalid(f"Move {n}: mate 0 must be given exactly when the move checkmates.")
        rows.append(
            MoveEval(
                game_id=game.id,
                ply=entry.ply,
                cp_before=entry.before.cp,
                mate_before=entry.before.mate,
                cp_after=entry.after.cp,
                mate_after=entry.after.mate,
                best_uci=entry.best_uci,
                move_class=classify_move(entry.before.score(), entry.after.score(), mover_white),
                engine=body.engine,
                search_limit=body.search_limit.model_dump(),
                source="browser",
            )
        )

    # Replace the previous set as a whole, in one transaction: never a mix of two analyses.
    db.execute(delete(MoveEval).where(MoveEval.game_id == game.id))
    db.add_all(rows)
    first_is_player = board_white_starts(game) == (game.player_color == "white")  # does ply 0 belong to the player?
    mates = mate_plies({r.ply: (r.mate_before, r.mate_after) for r in rows}, board_white_starts(game))  # P16.11
    if any((r.move_class in ("mistake", "blunder") or r.ply in mates) and (r.ply % 2 == 0) == first_is_player for r in rows):
        priority = 0 if background else 10
        enqueue(db, kind="check_mistakes", payload={"game_id": str(game.id)}, owner_id=visitor.id, priority=priority)
    db.commit()
    return _response(game, rows)


@router.get("/{game_id}/move-evals", response_model=MoveEvalsOut)
def read_move_evals(
    game_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)
) -> MoveEvalsOut:
    game = get_owned_game(db, game_id, visitor)
    rows = list(db.scalars(select(MoveEval).where(MoveEval.game_id == game.id).order_by(MoveEval.ply)))
    if not rows:
        raise ApiError(404, "MOVE_EVALS_NOT_FOUND", "This game's moves have not been scored yet.")
    return _response(game, rows)

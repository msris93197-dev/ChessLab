import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.pipeline import PIPELINE_VERSION
from app.api.games import get_owned_game
from app.db import get_db
from app.errors import ApiError
from app.models import AnalysisRun, TacticalEvidence, Visitor
from app.security import current_visitor

router = APIRouter(prefix="/v1", tags=["review"])
DEMO_FILE = Path(__file__).resolve().parents[2] / "data" / "demo_review.json"


class EvidenceOut(BaseModel):
    id: uuid.UUID
    ply: int
    concept: str
    kind: str  # missed_opportunity | left_piece_capturable (hanging) | allowed_tactic (P16.11)
    fen_before: str
    actual_san: str
    actual_uci: str
    candidate_san: str
    candidate_uci: str
    targets: list[dict[str, Any]]
    line_uci: list[str]
    line_san: list[str]
    cp_actual: int
    cp_candidate: int
    mate_candidate: int | None
    material_gain: int
    explanation: str


class ReviewOut(BaseModel):
    game_id: uuid.UUID
    pgn: str
    initial_fen: str
    player_color: str
    analysis_state: str  # not_started | running | succeeded | partial | failed
    pipeline_version: str
    engine: str | None
    limits: dict[str, Any]
    positions_total: int
    positions_analyzed: int
    findings: list[EvidenceOut]
    is_demo: bool = False


@router.get("/games/{game_id}/review", response_model=ReviewOut)
def read_review(game_id: uuid.UUID, visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> ReviewOut:
    game = get_owned_game(db, game_id, visitor)
    run = db.scalar(select(AnalysisRun).where(AnalysisRun.game_id == game.id, AnalysisRun.pipeline_version == PIPELINE_VERSION))
    findings = []
    if run is not None:
        rows = db.scalars(
            select(TacticalEvidence).where(TacticalEvidence.analysis_run_id == run.id).order_by(TacticalEvidence.ply)
        )
        findings = [EvidenceOut.model_validate(r, from_attributes=True) for r in rows]
    return ReviewOut(
        game_id=game.id,
        pgn=game.pgn,
        initial_fen=game.initial_fen,
        player_color=game.player_color,
        analysis_state=run.state if run else "not_started",
        pipeline_version=PIPELINE_VERSION,
        engine=run.engine_name if run else None,
        limits=run.limits if run else {},
        positions_total=run.positions_total if run else 0,
        positions_analyzed=run.positions_analyzed if run else 0,
        findings=findings,
    )


@router.get("/demo/review", response_model=ReviewOut)
def demo_review() -> ReviewOut:
    """Precomputed, public, and independent of the engine and of Lichess: always works for recruiters."""
    if not DEMO_FILE.exists():
        raise ApiError(404, "DEMO_MISSING", "The demo has not been generated yet.")
    return ReviewOut(**json.loads(DEMO_FILE.read_text(encoding="utf-8")), is_demo=True)

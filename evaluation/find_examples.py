"""Finds real-game example positions for a detector, to write the taxonomy's example tables (P16.09 onwards).

Run from services/backend, with the database and Stockfish available (for example inside the api container):

    cd services/backend
    uv run python ../../evaluation/find_examples.py pin --games 300 --want 6
    docker compose exec api python /evaluation/find_examples.py skewer --games 300 --want 6

It walks the player's turns of imported Lichess games and, wherever the detector's cheap geometry finds a candidate
other than the move played, asks the real engine (the detector's own limits) whether it is verified.
    positive  verified: the detector would report it (a missed idea that wins material or mates)
    negative  a geometric candidate the engine rejects (no material won in the line, or the move played was about as good)
Copy the clearest ones into docs/taxonomy.md and check each by hand on a board: these are candidates for examples,
not labels. Nothing is written to the database.
"""

import argparse
import random
import sys
from pathlib import Path

import chess
from sqlalchemy import select

backend_root = Path(__file__).resolve().parent.parent / "services" / "backend"
sys.path.insert(0, str(backend_root if backend_root.is_dir() else "/app"))
from app.analysis.detectors import DETECTORS, Context  # noqa: E402
from app.analysis.discovered import discovered_candidates  # noqa: E402
from app.analysis.forks import fork_candidates  # noqa: E402
from app.analysis.pins import line_candidates  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.domain.pgn import parse_single  # noqa: E402
from app.jobs.handlers import evaluator  # noqa: E402
from app.models import Game  # noqa: E402


def gives_mate(board: chess.Board, move: chess.Move) -> bool:
    board.push(move)
    try:
        return board.is_checkmate()
    finally:
        board.pop()


def geometry(concept: str, board: chess.Board, played: chess.Move) -> list[str]:
    """SAN of the cheap candidates for `concept` in this position (not the move played)."""
    if concept in ("pin", "skewer"):
        moves = [c.move for c in line_candidates(board) if c.kind == concept]
    elif concept == "discovered_attack":
        moves = [c.move for c in discovered_candidates(board)]
    elif concept == "mate":
        # Cheap filter (mate in 1 only; mates in 2 need the engine on every move): a mate in 1 was on the board, or
        # the move played lets the opponent mate in 1. The detector, with the engine, then decides.
        moves = [m for m in board.legal_moves if gives_mate(board, m)]
        after = board.copy(stack=False)
        after.push(played)
        if any(gives_mate(after, m) for m in after.legal_moves):
            moves.append(played)  # "allowed": listed as the move played
    elif concept == "fork":
        moves = [c.move for c in fork_candidates(board)]
    else:
        raise SystemExit(f"no geometry helper for {concept}: add one here")
    return sorted({board.san(m) for m in moves if m != played or concept == "mate"})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("concept", choices=sorted(DETECTORS))
    ap.add_argument("--games", type=int, default=300, help="how many games to walk (random, fixed seed)")
    ap.add_argument("--want", type=int, default=6, help="stop after this many positives AND negatives")
    ap.add_argument("--seed", type=int, default=20261215)
    args = ap.parse_args()
    detect = DETECTORS[args.concept]
    with SessionLocal() as db:
        games = db.scalars(select(Game).where(Game.source == "lichess").order_by(Game.id)).all()
    random.Random(args.seed).shuffle(games)
    ev = evaluator()
    positives, negatives = [], []
    for game in games[: args.games]:
        parsed = parse_single(game.pgn)
        us = chess.WHITE if game.player_color == "white" else chess.BLACK
        board = chess.Board(parsed.initial_fen)
        for ply, uci in enumerate(parsed.moves_uci):
            move = chess.Move.from_uci(uci)
            if board.turn == us and ply >= 6:
                cands = geometry(args.concept, board, move)
                if cands:
                    found = detect(Context(board.copy(), ply, move, ev))
                    row = {
                        "fen": board.fen(),
                        "played": board.san(move),
                        "candidates": cands,
                        "game": f"lichess:{game.source_game_id}",
                        "ply": ply,
                    }
                    if found:
                        f = found[0]
                        gap = f["cp_candidate"] - f["cp_actual"]
                        line = " ".join(f["line_san"][:6])
                        pos = {"move": f["candidate_san"], "gain": f["material_gain"], "gap_cp": gap, "line": line}
                        positives.append(row | pos)
                        print("POSITIVE", positives[-1], flush=True)
                    elif len(negatives) < args.want:
                        negatives.append(row)
                        print("NEGATIVE", row, flush=True)
            board.push(move)
            if len(positives) >= args.want and len(negatives) >= args.want:
                break
        if len(positives) >= args.want and len(negatives) >= args.want:
            break
    print(f"\n{len(positives)} positives, {len(negatives)} negatives from {args.concept}")
    ev.close()


if __name__ == "__main__":
    main()

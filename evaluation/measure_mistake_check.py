"""P16.16: how long the server's mistake check takes per game, with every detector switched on.

The browser normally scores the moves; here the server's Stockfish stands in for it (same depth, 14), so the
mistake check gets realistic move classes. Only the check itself is timed, with the server's normal engine
settings (ANALYSIS_DEPTH / ANALYSIS_TIME_S). Run it inside the API image (it has Stockfish), from the repo root, after
`docker compose up --build -d` (in Git Bash put MSYS_NO_PATHCONV=1 in front):

  docker compose run --rm -v "$(pwd)/evaluation:/ev" api python /ev/measure_mistake_check.py --games 30

Prints one line per game and then p50 / p90 / max. Nothing is written to the database.
"""

import argparse
import random
import statistics
import time

import chess
from sqlalchemy import select

from app.analysis.engine import StockfishEvaluator
from app.analysis.mistakes import check_mistakes, mate_plies
from app.analysis.move_classes import Score, classify_move
from app.config import get_settings
from app.db import SessionLocal
from app.domain.pgn import PgnError, parse_single
from app.models import Game


def white_score(board: chess.Board, browser: StockfishEvaluator) -> Score:
    """The position's score from White's point of view, as the browser would store it."""
    if board.is_checkmate():
        return Score(mate=0)
    if board.is_game_over():
        return Score(cp=0)
    ev = browser.eval_best(board)
    sign = 1 if board.turn == chess.WHITE else -1
    return Score(mate=ev.mate * sign) if ev.mate is not None else Score(cp=ev.cp * sign)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=30)
    ap.add_argument("--seed", type=int, default=20261216)
    args = ap.parse_args()
    s = get_settings()
    browser = StockfishEvaluator(s.stockfish_path, 1, 16, 14, 30.0)  # depth 14, like the review page
    server = StockfishEvaluator(s.stockfish_path, s.engine_threads, s.engine_hash_mb, s.analysis_depth, s.analysis_time_s)

    with SessionLocal() as db:
        games = list(db.scalars(select(Game).order_by(Game.id)))
    random.Random(args.seed).shuffle(games)

    times, checked, named = [], 0, 0
    for game in games[: args.games]:
        try:
            parsed = parse_single(game.pgn)
        except PgnError:
            continue
        board = chess.Board(parsed.initial_fen)
        scores = [white_score(board, browser)]
        for uci in parsed.moves_uci:
            board.push_uci(uci)
            scores.append(white_score(board, browser))
        white_starts = chess.Board(parsed.initial_fen).turn == chess.WHITE
        classes, mate_scores = {}, {}
        for ply in range(len(parsed.moves_uci)):
            mover_white = (ply % 2 == 0) == white_starts
            classes[ply] = classify_move(scores[ply], scores[ply + 1], mover_white)
            mate_scores[ply] = (scores[ply].mate, scores[ply + 1].mate)

        start = time.perf_counter()
        result = check_mistakes(
            parsed.initial_fen,
            parsed.moves_uci,
            game.player_color,
            classes,
            server,
            s.max_mistakes_checked,
            s.max_candidates_per_position,
            mates=mate_plies(mate_scores, white_starts),
        )
        seconds = time.perf_counter() - start
        times.append(seconds)
        checked += len(result.labels)
        named += sum(1 for c in result.labels.values() if c)
        print(
            f"{game.id}  plies {len(parsed.moves_uci):3d}  checked {len(result.labels):2d}  "
            f"named {sum(1 for c in result.labels.values() if c):2d}  {seconds:5.1f} s",
            flush=True,
        )

    browser.close()
    server.close()
    if not times:
        print("no games")
        return
    times.sort()
    p90 = times[min(len(times) - 1, int(0.9 * len(times)))]
    print(f"\n{len(times)} games, {checked} mistakes checked, {named} named")
    print(f"mistake check per game: p50 {statistics.median(times):.1f} s, p90 {p90:.1f} s, max {times[-1]:.1f} s")
    print(f"per checked mistake: {sum(times) / max(checked, 1):.2f} s")


if __name__ == "__main__":
    main()

"""Engine worksheet for labelling the P16.13 tasks (pin, skewer, discovered attack, mate). Like label_assist_fork.py it
does NOT import the detector (app.analysis): the facts come from python-chess and Stockfish directly, at depth 20.

  python label_assist_tactic.py <concept> labels/pin_positions_v1.csv labels/pin_positions_v1.engine.csv [stockfish]

For every sampled turn it records:
  gap_cp        best move score minus the score of the move played (side to move's point of view)
  best_san      the engine's best move, and line_san its line (10 plies)
  mate_best     mate in N for the side to move after the best move (negative: being mated), if any
  mate_played   the same after the move played: a negative value means the move played allows a mate
  gain10        material our side wins over the first 10 plies of the best line (pawn 1, minor 3, rook 5, queen 9)
  new_attacks   enemy king or non-pawn pieces that our pieces attack after the best move and did not before, as
                piece@square<-attacker@square: a pin, skewer or discovered attack shows up here as a line piece
                (bishop, rook, queen) newly attacking along a line, or a piece uncovered by the moving piece
  suggested     1 / 0, with "?" when a human must decide the pattern; the human decides every final label

The geometry is deliberately simple: the labeller applies the taxonomy (Parts 4 to 6) by looking at the board.
"""

import csv
import sys

import chess
import chess.engine

DEPTH = 20
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
MATE = 100_000
CONCEPTS = ("pin", "skewer", "discovered_attack", "mate")


def board_from(row: dict) -> chess.Board:
    board = chess.Board(row["start_fen"])
    for uci in filter(None, row["history_uci"].split()):
        board.push_uci(uci)
    return board


def material(board: chess.Board, color: chess.Color) -> int:
    return sum(VALUES[p.piece_type] * (1 if p.color == color else -1) for p in board.piece_map().values())


def gain_after(board: chess.Board, line: list[chess.Move], plies: int) -> int | None:
    us, b = board.turn, board.copy()
    start = material(b, us)
    for move in line[:plies]:
        if move not in b.legal_moves:
            return None
        b.push(move)
    return material(b, us) - start


def attacked(board: chess.Board, us: chess.Color) -> set[tuple[int, int]]:
    """(target square, attacker square) for every enemy king or non-pawn piece that one of our pieces attacks."""
    pairs = set()
    for square, piece in board.piece_map().items():
        if piece.color != us and piece.piece_type != chess.PAWN:
            for attacker in board.attackers(us, square):
                pairs.add((square, attacker))
    return pairs


def new_attacks(board: chess.Board, move: chess.Move) -> list[str]:
    us = board.turn
    before = attacked(board, us)
    after = board.copy(stack=False)
    after.push(move)
    out = []
    for target, attacker in sorted(attacked(after, us) - before):  # the moved piece counts from its new square
        piece, by = after.piece_at(target), after.piece_at(attacker)
        out.append(
            f"{chess.piece_name(piece.piece_type)}@{chess.square_name(target)}"
            f"<-{chess.piece_name(by.piece_type)}@{chess.square_name(attacker)}"
        )
    return out


def mate_of(info: dict, us: chess.Color) -> int | None:
    return info["score"].pov(us).mate()


def score(info: dict, us: chess.Color) -> int:
    return info["score"].pov(us).score(mate_score=MATE)


def suggest(concept: str, gap: int, gain10: int | None, mate_best: int | None, mate_played: int | None) -> str:
    if concept == "mate":
        missed = mate_best is not None and 0 < mate_best <= 2 and not (mate_played is not None and mate_played > 0)
        allowed = mate_played is not None and -2 <= mate_played < 0 and not (mate_best is not None and mate_best < 0)
        return "1" if missed or allowed else "0"
    wins = (mate_best is not None and mate_best > 0) or (gain10 is not None and gain10 >= 2)
    return "?" if gap >= 150 and wins else "0"  # the pattern itself is for the human to judge on the board


def main(concept: str, src: str, dst: str, stockfish: str) -> None:
    if concept not in CONCEPTS:
        raise SystemExit(f"concept must be one of {', '.join(CONCEPTS)}")
    engine = chess.engine.SimpleEngine.popen_uci(stockfish)
    engine.configure({"Threads": 1, "Hash": 64})
    out = []
    for row in csv.DictReader(open(src, encoding="utf-8")):
        board = board_from(row)
        us = board.turn
        played_move = chess.Move.from_uci(row["actual_uci"])
        played = engine.analyse(board, chess.engine.Limit(depth=DEPTH), root_moves=[played_move])
        best = engine.analyse(board, chess.engine.Limit(depth=DEPTH))
        best_move = best["pv"][0]
        gap = score(best, us) - score(played, us)
        gain10 = gain_after(board, best["pv"], 10)
        mate_best, mate_played = mate_of(best, us), mate_of(played, us)
        suggested = suggest(concept, gap, gain10, mate_best, mate_played)
        out.append(
            {
                "position_id": row["position_id"],
                "move_san": board.san(played_move),
                "best_san": board.san(best_move),
                "score_played": score(played, us),
                "score_best": score(best, us),
                "gap_cp": gap,
                "mate_best": "" if mate_best is None else mate_best,
                "mate_played": "" if mate_played is None else mate_played,
                "gain10": gain10,
                "new_attacks": " ".join(new_attacks(board, best_move)) if best_move != played_move else "",
                "line_san": board.variation_san(best["pv"][:10]),
                "played_line_san": board.variation_san(played["pv"][:6]),
                "suggested": suggested,
            }
        )
        print(row["position_id"], suggested, gap, flush=True)
    engine.quit()
    with open(dst, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "stockfish")

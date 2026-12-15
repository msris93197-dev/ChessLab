"""Engine worksheet for labelling Task E (missed fork by any piece, P16.08). Does NOT import the detector
(app.analysis): the facts below come from python-chess and Stockfish directly, deeper than the detector searches.

  python label_assist_fork.py labels/fork_positions_v1.csv labels/fork_positions_v1.engine.csv [stockfish]

For every sampled turn it records, at depth 20 (no time limit; the detector uses depth 14 / 0.5 s):
  gap_cp      best move score minus the score of the move played (side to move's point of view)
  best_san    the engine's best move; best_fork: does it attack 2+ enemy pieces (king, or any non-pawn) at once?
  fork_piece  the piece that makes that move; targets: what it attacks
  gain10      material our side wins over the first 10 plies of the best line (pawn 1, minor 3, rook 5, queen 9)
  other_fork  another legal fork move scoring within 50 cp of the best move (the player had more than one way)
  suggested   1 / 0, with "?" for borderline cases; a human decides the final label (and fills label_piece)
The geometry here is deliberately simple and independent of forks.py: it lists every enemy king or non-pawn piece the
moved piece attacks, defended or not. The human applies the taxonomy (Part 3) rules when deciding.
"""

import csv
import sys

import chess
import chess.engine

DEPTH = 20
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
MATE = 100_000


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


def attacked_targets(board: chess.Board, move: chess.Move) -> list[str]:
    """Enemy king or non-pawn pieces the moved piece attacks right after `move`."""
    after = board.copy(stack=False)
    after.push(move)
    out = []
    for square in after.attacks(move.to_square):
        piece = after.piece_at(square)
        if piece is not None and piece.color != board.turn and piece.piece_type != chess.PAWN:
            out.append(f"{chess.piece_name(piece.piece_type)}@{chess.square_name(square)}")
    return out


def score(info: dict, us: chess.Color) -> int:
    return info["score"].pov(us).score(mate_score=MATE)


def main(src: str, dst: str, stockfish: str) -> None:
    engine = chess.engine.SimpleEngine.popen_uci(stockfish)
    engine.configure({"Threads": 1, "Hash": 64})
    out = []
    for row in csv.DictReader(open(src, encoding="utf-8")):
        board = board_from(row)
        us = board.turn
        played_move = chess.Move.from_uci(row["actual_uci"])
        played = engine.analyse(board, chess.engine.Limit(depth=DEPTH), root_moves=[played_move])
        top = engine.analyse(board, chess.engine.Limit(depth=DEPTH), multipv=3)
        best = top[0]
        best_move = best["pv"][0]
        gap = score(best, us) - score(played, us)
        targets = attacked_targets(board, best_move)
        best_fork = len(targets) >= 2 and best_move != played_move
        gain10 = gain_after(board, best["pv"], 10)
        others = [
            board.san(info["pv"][0]) for info in top[1:]
            if info.get("pv") and info["pv"][0] != played_move and len(attacked_targets(board, info["pv"][0])) >= 2
            and score(best, us) - score(info, us) <= 50
        ]
        mate = abs(score(best, us)) >= MATE - 1000
        suggested = "1" if best_fork and gap >= 150 and (mate or (gain10 is not None and gain10 >= 2)) else "0"
        flags = []
        if best_fork and 120 <= gap < 200:
            flags.append("gap-borderline")
        if best_fork and gap >= 150 and gain10 is not None and 1 <= gain10 < 2:
            flags.append("gain-borderline")
        if not best_fork and others and gap >= 150:
            flags.append("fork-is-second-best")
        if board.is_check():
            flags.append("in-check")
        if flags:
            suggested += "?"
        out.append(
            {
                "position_id": row["position_id"],
                "move_san": board.san(played_move),
                "best_san": board.san(best_move),
                "score_played": score(played, us),
                "score_best": score(best, us),
                "gap_cp": gap,
                "best_fork": "yes" if best_fork else "no",
                "fork_piece": chess.piece_name(board.piece_type_at(best_move.from_square)) if best_fork else "",
                "targets": " ".join(targets) if best_fork else "",
                "gain10": gain10,
                "other_fork": " ".join(others),
                "line_san": board.variation_san(best["pv"][:10]),
                "suggested": suggested,
                "flags": " ".join(flags),
            }
        )
        print(row["position_id"], suggested, gap, " ".join(flags), flush=True)
    engine.quit()
    with open(dst, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(out[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "stockfish")

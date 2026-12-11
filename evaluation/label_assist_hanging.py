"""Engine worksheet for labelling Task C (left a piece hanging). Does NOT import the detector (app.analysis.hanging):
the facts below are computed from python-chess and Stockfish directly, deeper than the detector searches.

  python label_assist_hanging.py labels/hanging_positions_v1.csv labels/hanging_positions_v1.engine.csv [stockfish]

For every sampled turn it records, at depth 20 (no time limit; the detector uses depth 14 / 0.5 s):
  gap_cp        best move score minus the score of the move played (side to move's point of view)
  reply         the opponent's first reply in the line after the move played
  victim        the piece of ours that reply captures, if any; attacker; defended (is the square defended after our move)
  loss6, loss10 material our side is down after 6 and 10 plies of that line, starting with our move
  suggested     1 / 0 / ? from the concept rule in SPEC.md (Task C); a human decides the final label
"""

import csv
import sys

import chess
import chess.engine

DEPTH = 20
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
MATE = 100_000


def material(board: chess.Board, color: chess.Color) -> int:
    return sum(VALUES[p.piece_type] * (1 if p.color == color else -1) for p in board.piece_map().values())


def loss_after(board: chess.Board, line: list[chess.Move], plies: int, us: chess.Color) -> int | None:
    b = board.copy()
    start = material(b, us)
    for move in line[:plies]:
        if move not in b.legal_moves:
            return None
        b.push(move)
    return start - material(b, us)


def board_from(row: dict) -> chess.Board:
    board = chess.Board(row["start_fen"])
    for uci in filter(None, row["history_uci"].split()):
        board.push_uci(uci)
    return board


def score(info: dict, us: chess.Color) -> int:
    return info["score"].pov(us).score(mate_score=MATE)


def main(src: str, dst: str, stockfish: str) -> None:
    engine = chess.engine.SimpleEngine.popen_uci(stockfish)
    engine.configure({"Threads": 1, "Hash": 64})
    rows = list(csv.DictReader(open(src, encoding="utf-8")))
    out = []
    for row in rows:
        board = board_from(row)
        us = board.turn
        move = chess.Move.from_uci(row["actual_uci"])
        played = engine.analyse(board, chess.engine.Limit(depth=DEPTH), root_moves=[move])
        best = engine.analyse(board, chess.engine.Limit(depth=DEPTH))
        line = played.get("pv", [move])
        gap = score(best, us) - score(played, us)
        after = board.copy()
        after.push(move)
        reply = line[1] if len(line) > 1 else None
        victim = attacker = defended = ""
        captures_ours = strict_rule3 = False
        if reply is not None and after.is_capture(reply):
            target = reply.to_square if not after.is_en_passant(reply) else reply.to_square + (8 if us == chess.BLACK else -8)
            v, a = after.piece_at(target), after.piece_at(reply.from_square)
            if v is not None and v.color == us:
                captures_ours = True
                victim, attacker = chess.piece_name(v.piece_type), chess.piece_name(a.piece_type)
                defended = "yes" if after.attackers(us, target) else "no"
                strict_rule3 = defended == "no" or VALUES[a.piece_type] < VALUES[v.piece_type]
        loss6, loss10 = loss_after(board, line, 6, us), loss_after(board, line, 10, us)
        suggested = "1" if gap >= 200 and captures_ours and loss6 is not None and loss6 >= 2 else "0"
        flags = []
        if 150 <= gap < 250:
            flags.append("gap-borderline")
        if captures_ours and loss6 is not None and loss6 >= 2 and (loss10 is not None and loss10 < 2):
            flags.append("won-back-by-ply-10")
        if captures_ours and gap >= 200 and loss6 is not None and 1 <= loss6 < 2:
            flags.append("loss-borderline")
        if suggested == "1" and victim == "pawn":
            flags.append("pawn-victim")
        if suggested == "1" and not strict_rule3:
            flags.append("fails-strict-rule3")
        if abs(score(played, us)) >= MATE - 1000 or abs(score(best, us)) >= MATE - 1000:
            flags.append("mate-score")
        if gap >= 200 and not captures_ours:
            flags.append("blunder-not-capture")
        if any(f in flags for f in ("gap-borderline", "won-back-by-ply-10", "loss-borderline", "pawn-victim")):
            suggested += "?"
        out.append(
            {
                "position_id": row["position_id"],
                "move_san": board.san(move),
                "best_san": board.san(best["pv"][0]) if best.get("pv") else "",
                "score_played": score(played, us),
                "score_best": score(best, us),
                "gap_cp": gap,
                "reply_san": after.san(reply) if reply is not None and reply in after.legal_moves else "",
                "victim": victim,
                "attacker": attacker,
                "defended": defended,
                "loss6": loss6,
                "loss10": loss10,
                "line_san": board.variation_san(line[:10]),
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

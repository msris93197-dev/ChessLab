// Small pure functions: easy to unit-test with Vitest, no React involved.
import { Chess, type Square } from "chess.js";

export const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export function isPromotion(chess: Chess, from: Square, to: Square): boolean {
  const piece = chess.get(from);
  if (!piece || piece.type !== "p") return false;
  const lastRank = piece.color === "w" ? "8" : "1";
  if (!to.endsWith(lastRank)) return false;
  return chess.moves({ square: from, verbose: true }).some((m) => m.to === to);
}

export function uciOf(move: { from: string; to: string; promotion?: string }): string {
  return move.from + move.to + (move.promotion ?? "");
}

export function parseUci(uci: string): { from: Square; to: Square; promotion?: string } {
  return { from: uci.slice(0, 2) as Square, to: uci.slice(2, 4) as Square, promotion: uci[4] };
}

export type Status = {
  over: boolean;
  text: string;
  result: "1-0" | "0-1" | "1/2-1/2" | "*";
  /** PGN Termination header when the game did not end on the board (P15.12). */
  termination?: "time forfeit";
};

/** How a game ended off the board: a resignation, or a flag fall on the clock (P15.12). */
export type Ending = { by: "resign" | "time"; side: "w" | "b" } | null;

/** False when `color` has only a king, or a king and one bishop or knight: it can never checkmate.
 *  (FIDE asks whether mate is possible by any legal sequence; this covers the cases that matter here.) */
export function canStillMate(chess: Chess, color: "w" | "b"): boolean {
  const pieces = chess.board().flat().filter((p) => p && p.color === color && p.type !== "k");
  return !(pieces.length === 0 || (pieces.length === 1 && (pieces[0]!.type === "b" || pieces[0]!.type === "n")));
}

export function statusOf(chess: Chess, ending: Ending = null): Status {
  if (ending?.by === "resign") {
    const r = ending.side;
    return { over: true, text: `${r === "w" ? "White" : "Black"} resigned.`, result: r === "w" ? "0-1" : "1-0" };
  }
  if (ending?.by === "time") {
    const loser = ending.side === "w" ? "White" : "Black";
    const winner = ending.side === "w" ? "b" : "w";
    if (!canStillMate(chess, winner)) {
      return { over: true, text: `${loser} ran out of time, but ${winner === "w" ? "White" : "Black"} cannot checkmate: draw.`,
        result: "1/2-1/2", termination: "time forfeit" };
    }
    return { over: true, text: `${loser} lost on time.`, result: ending.side === "w" ? "0-1" : "1-0", termination: "time forfeit" };
  }
  const side = chess.turn() === "w" ? "White" : "Black";
  if (chess.isCheckmate()) return { over: true, text: `Checkmate. ${side} loses.`, result: chess.turn() === "w" ? "0-1" : "1-0" };
  if (chess.isStalemate()) return { over: true, text: "Draw by stalemate.", result: "1/2-1/2" };
  if (chess.isInsufficientMaterial()) return { over: true, text: "Draw: insufficient material.", result: "1/2-1/2" };
  if (chess.isThreefoldRepetition()) return { over: true, text: "Draw by threefold repetition.", result: "1/2-1/2" };
  if (chess.isDraw()) return { over: true, text: "Draw by the 50-move rule.", result: "1/2-1/2" };
  return { over: false, text: chess.isCheck() ? `${side} is in check.` : `${side} to move.`, result: "*" };
}

/** Builds a standard PGN from SAN moves, so we do not depend on any library's header API. */
export function buildPgn(sanMoves: string[], headers: Record<string, string>): string {
  const head = Object.entries(headers).map(([k, v]) => `[${k} "${v.replace(/"/g, "'")}"]`).join("\n");
  const body: string[] = [];
  sanMoves.forEach((san, i) => {
    if (i % 2 === 0) body.push(`${i / 2 + 1}. ${san}`);
    else body.push(san);
  });
  return `${head}\n\n${body.join(" ")} ${headers.Result ?? "*"}\n`;
}

/** FEN before each ply, plus the final position: positions[i] is the board before move i. */
export function positionsFromPgn(pgn: string): { positions: string[]; sans: string[]; ucis: string[] } {
  const chess = new Chess();
  chess.loadPgn(pgn);
  const history = chess.history({ verbose: true });
  return {
    positions: [...history.map((m) => m.before), chess.fen()],
    sans: history.map((m) => m.san),
    ucis: history.map((m) => uciOf(m)),
  };
}

export type TypedMove = { from: Square; to: Square; promotion?: string } | { error: string };

const SAN = /^([NBRQK])?([a-h])?([1-8])?x?([a-h][1-8])(?:=?([QRBN]))?$/;

/** P15.11: a move typed as SAN (Nf3, exd5, O-O, e8=Q) or UCI (g1f3, e7e8q). Returns the move, or an error to show.
 *  A promotion typed without a piece (e8, e7e8) comes back without `promotion`, so the usual dialog asks for it. */
export function parseTypedMove(chess: Chess, text: string): TypedMove {
  const raw = text.trim().replace(/[+#!?]+$/, "");
  if (!raw) return { error: "Type a move, for example Nf3 or e2e4." };
  const legal = chess.moves({ verbose: true });
  const illegal = { error: `${text.trim()} is not a legal move here.` };

  if (/^[a-h][1-8][a-h][1-8][qrbn]?$/i.test(raw)) { // UCI
    const from = raw.slice(0, 2).toLowerCase();
    const to = raw.slice(2, 4).toLowerCase();
    const promo = raw[4]?.toLowerCase();
    const options = legal.filter((m) => m.from === from && m.to === to && (!promo || m.promotion === promo));
    if (options.length === 0) return illegal;
    return { from: options[0].from, to: options[0].to, promotion: options[0].promotion && promo };
  }

  if (/^[0oO]-[0oO](-[0oO])?$/.test(raw)) { // castling, also typed with zeros or lowercase o
    const san = raw.length > 3 ? "O-O-O" : "O-O";
    const castle = legal.find((m) => m.san.replace(/[+#]/g, "") === san);
    return castle ? { from: castle.from, to: castle.to } : illegal;
  }

  // Piece letters must be capitals in SAN; accept nf3/qd1/rd1/kd1 (not "b", which could be a pawn on the b-file).
  const san = /^[nrqk][a-h1-8x]/.test(raw) ? raw[0].toUpperCase() + raw.slice(1) : raw;
  const parts = SAN.exec(san.replace(/=?([qrbn])$/i, (_, p: string) => p.toUpperCase())); // e8=q, e8q, e8Q -> e8Q
  if (!parts) return illegal;
  const [, piece = "P", file, rank, to, promo] = parts;
  const options = legal.filter((m) => m.piece.toUpperCase() === piece && m.to === to
    && (!file || m.from[0] === file) && (!rank || m.from[1] === rank)
    && (!promo || m.promotion === promo.toLowerCase()));
  if (options.length === 0) return illegal;
  const squares = new Set(options.map((m) => m.from));
  if (squares.size > 1) {
    return { error: `${text.trim()} is ambiguous: write ${[...new Set(options.map((m) => m.san))].join(" or ")}.` };
  }
  const move = options[0];
  return { from: move.from, to: move.to, promotion: promo && move.promotion };
}

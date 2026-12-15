// P16.02: scores every position of a game with the browser's Stockfish (ADR 0007). Pure apart from the
// engine passed in, so tests can use a fake one.
import { Chess } from "chess.js";
import type { SideScore } from "../engine/stockfish";
import { type Accuracy, classifyMove, gameAccuracy, type MoveClass, type Score } from "./moveClasses";

/** Recorded on every result so scores from different engines or depths are never mixed up. */
export const ANALYSIS_ENGINE = "stockfish.js 19.0.1 lite";
// The fixed search limit (ADR 0007). Measured on 2026-12-14 on a laptop: see OPERATIONS.md, "Full game analysis".
export const ANALYSIS_DEPTH = 14; // the same depth as the server's engine

export interface Evaluator {
  analyse(fen: string, depth: number): Promise<{ score: SideScore; best: string | null }>;
}

export type PlyEval = {
  ply: number; // 0-based, as in tactical_evidence
  color: "white" | "black"; // the side that played this move
  san: string;
  uci: string;
  before: Score; // White's view
  after: Score;
  best_uci: string | null; // the engine's best move in the position before
  best_score: Score; // the score of that best move, which is the score of the position before
  class: MoveClass | null;
  checked?: boolean; // P16.05: the server has looked for a tactic behind this mistake
  tactic?: string | null; // the concept it found, or null = no pattern identified
};

/** P16.05: how many of the player's mistakes and blunders the server has checked, and how many it could name. */
export type Coverage = { mistakes: number; checked: number; named: number };

export type GameAnalysis = {
  engine: string;
  search_limit: { depth: number };
  plies: PlyEval[];
  accuracy: Accuracy;
  source?: string; // "browser" on results the server has stored (P16.03)
  coverage?: Coverage; // on stored results only (P16.05)
};

export function uploadBody(result: GameAnalysis) {
  return {
    engine: result.engine,
    search_limit: result.search_limit,
    plies: result.plies.map((p) => ({ ply: p.ply, before: p.before, after: p.after, best_uci: p.best_uci })),
  };
}

export class AnalysisCancelled extends Error {
  constructor() {
    super("Analysis cancelled");
  }
}

function toWhite(score: SideScore, whiteToMove: boolean): Score {
  if (whiteToMove) return score;
  return score.mate === null ? { cp: -score.cp, mate: null } : { cp: null, mate: -score.mate };
}

/** Scores the start position and the position after every move: n moves mean n + 1 searches.
 *  Finished positions are not searched: checkmate is mate 0, stalemate and insufficient material are 0. */
export async function analyseGame(
  pgn: string,
  engine: Evaluator,
  { depth = ANALYSIS_DEPTH, onProgress, signal }: {
    depth?: number; onProgress?: (done: number, total: number) => void; signal?: AbortSignal;
  } = {},
): Promise<GameAnalysis> {
  const chess = new Chess();
  chess.loadPgn(pgn);
  const history = chess.history({ verbose: true });
  const fens = [...history.map((m) => m.before), chess.fen()];
  const total = fens.length;
  const scores: Score[] = [];
  const best: (string | null)[] = [];
  onProgress?.(0, total);

  for (const fen of fens) {
    if (signal?.aborted) throw new AnalysisCancelled();
    const position = new Chess(fen);
    if (position.isCheckmate()) {
      scores.push({ cp: null, mate: 0 });
      best.push(null);
    } else if (position.isStalemate() || position.isInsufficientMaterial()) {
      scores.push({ cp: 0, mate: null });
      best.push(null);
    } else {
      const result = await engine.analyse(fen, depth);
      if (signal?.aborted) throw new AnalysisCancelled();
      scores.push(toWhite(result.score, position.turn() === "w"));
      best.push(result.best);
    }
    onProgress?.(scores.length, total);
  }

  const plies = history.map((m, i): PlyEval => ({
    ply: i,
    color: m.color === "w" ? "white" : "black",
    san: m.san,
    uci: m.from + m.to + (m.promotion ?? ""),
    before: scores[i],
    after: scores[i + 1],
    best_uci: best[i],
    best_score: scores[i],
    class: classifyMove(scores[i], scores[i + 1], m.color === "w"),
  }));
  const whiteStarts = new Chess(fens[0]).turn() === "w";
  return { engine: ANALYSIS_ENGINE, search_limit: { depth }, plies, accuracy: gameAccuracy(scores, whiteStarts) };
}

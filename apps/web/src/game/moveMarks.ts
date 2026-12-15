// P16.04: how move scores are shown on the review page.
import { Chess } from "chess.js";
import type { GameAnalysis } from "./analyseGame";
import { type MoveClass, type Score, whiteCp, winPercent } from "./moveClasses";

/** The usual annotation symbols. */
export const MARK: Record<MoveClass, string> = { inaccuracy: "?!", mistake: "?", blunder: "??" };

export const CLASS_LABEL: Record<MoveClass, string> = { inaccuracy: "Inaccuracy", mistake: "Mistake", blunder: "Blunder" };

/** A score from White's point of view, as players read it: +0.35, −1.20, #3 (White mates), #−2 (Black mates).
 *  Mate 0 is a finished game: "#" (checkmate on the board). */
export function formatScore(score: Score): string {
    if (score.mate !== null) return score.mate === 0 ? "#" : score.mate > 0 ? `#${score.mate}` : `#−${-score.mate}`;
    const pawns = score.cp / 100;
    if (pawns === 0) return "0.00";
    return `${pawns > 0 ? "+" : "−"}${Math.abs(pawns).toFixed(2)}`;
}

/** SAN of a UCI move in a position, or the UCI text if it is not legal there. */
export function sanOf(fen: string, uci: string): string {
    try {
        const chess = new Chess(fen);
        return chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] }).san;
    } catch {
        return uci;
    }
}

/** The ply number shown to players: "12." for White's move, "12…" for Black's. */
export function moveLabel(ply: number, color: "white" | "black", whiteStarts = true): string {
    const offset = whiteStarts ? 0 : 1;
    const n = Math.floor((ply + offset) / 2) + 1;
    return color === "white" ? `${n}.` : `${n}…`;
}

/** White's win % at every position (start position first), for the evaluation graph. */
export function winSeries(result: GameAnalysis): number[] {
    if (!result.plies.length) return [];
    const first = result.plies[0];
    const series = [winPercent(whiteCp(first.before, first.color === "white"))];
    for (const p of result.plies) series.push(winPercent(whiteCp(p.after, p.color !== "white")));
    return series;
}

export type Counts = Record<MoveClass, number>;

/** Number of inaccuracies, mistakes and blunders for one side. */
export function countClasses(result: GameAnalysis, color: "white" | "black"): Counts {
    const counts: Counts = { inaccuracy: 0, mistake: 0, blunder: 0 };
    for (const p of result.plies) if (p.color === color && p.class) counts[p.class] += 1;
    return counts;
}

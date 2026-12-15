import { describe, expect, it } from "vitest";
import type { GameAnalysis, PlyEval } from "./analyseGame";
import type { Score } from "./moveClasses";
import { countClasses, formatScore, moveLabel, sanOf, winSeries } from "./moveMarks";

// P16.04: how scores and moves are shown on the review page.
const cp = (value: number): Score => ({ cp: value, mate: null });
const mate = (value: number): Score => ({ cp: null, mate: value });

describe("formatScore", () => {
    it("shows pawns with a sign, from White's view", () => {
        expect(formatScore(cp(35))).toBe("+0.35");
        expect(formatScore(cp(-120))).toBe("−1.20");
        expect(formatScore(cp(0))).toBe("0.00");
    });
    it("shows mates", () => {
        expect(formatScore(mate(3))).toBe("#3");
        expect(formatScore(mate(-2))).toBe("#−2");
        expect(formatScore(mate(0))).toBe("#");
    });
});

describe("moves", () => {
    it("turns UCI into SAN in a position, and keeps UCI when it is not legal", () => {
        const start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
        expect(sanOf(start, "g1f3")).toBe("Nf3");
        expect(sanOf(start, "e2e5")).toBe("e2e5");
    });
    it("labels moves like a score sheet", () => {
        expect(moveLabel(0, "white")).toBe("1.");
        expect(moveLabel(1, "black")).toBe("1…");
        expect(moveLabel(22, "white")).toBe("12.");
        expect(moveLabel(0, "black", false)).toBe("1…"); // a game from a position where Black moves first
        expect(moveLabel(1, "white", false)).toBe("2.");
    });
});

describe("a scored game", () => {
    const ply = (n: number, color: "white" | "black", before: Score, after: Score, cls: PlyEval["class"]): PlyEval =>
        ({ ply: n, color, san: "x", uci: "e2e4", before, after, best_uci: "e2e4", best_score: before, class: cls });
    const game: GameAnalysis = {
        engine: "test", search_limit: { depth: 1 }, accuracy: { white: 90, black: 80 },
        plies: [ply(0, "white", cp(0), cp(-200), "mistake"), ply(1, "black", cp(-200), cp(300), "blunder"),
        ply(2, "white", cp(300), mate(0), null)],
    };

    it("gives White's win % at every position, the start first", () => {
        const series = winSeries(game);
        expect(series).toHaveLength(4);
        expect(series[0]).toBe(50);
        expect(series[1]).toBeLessThan(50);
        expect(series[3]).toBeCloseTo(97.5447, 4); // checkmate delivered by White counts as +1000 cp
    });

    it("counts classes per side", () => {
        expect(countClasses(game, "white")).toEqual({ inaccuracy: 0, mistake: 1, blunder: 0 });
        expect(countClasses(game, "black")).toEqual({ inaccuracy: 0, mistake: 0, blunder: 1 });
    });
});

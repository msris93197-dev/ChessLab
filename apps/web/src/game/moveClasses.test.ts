import { describe, expect, it } from "vitest";
import { parseInfoScore } from "../engine/stockfish";
import { type GameAnalysis, analyseGame, type Evaluator } from "./analyseGame";
import { classifyMove, gameAccuracy, moveAccuracy, type Score, winningChances, winPercent } from "./moveClasses";

// P16.02: the rules of ADR 0007. Expected numbers were computed separately (Python) from the formulas in the ADR.
const cp = (value: number): Score => ({ cp: value, mate: null });
const mate = (value: number): Score => ({ cp: null, mate: value });

describe("winning chances (ADR 0007)", () => {
  it("matches the formula, clamped at ±1000 cp", () => {
    expect(winningChances(0)).toBe(0);
    expect(winningChances(100)).toBeCloseTo(0.182052, 6);
    expect(winningChances(-100)).toBeCloseTo(-0.182052, 6);
    expect(winPercent(300)).toBeCloseTo(75.1126, 4);
    expect(winPercent(1000)).toBeCloseTo(97.5447, 4);
    expect(winPercent(5000)).toBe(winPercent(1000));
  });
});

describe("move classes (ADR 0007)", () => {
  // From an equal position, White's move loses 0.1 / 0.2 / 0.3 winning chances at about −54.5 / −110.1 / −168.1 cp.
  it("uses the 0.1 / 0.2 / 0.3 thresholds", () => {
    expect(classifyMove(cp(0), cp(-54), true)).toBeNull();
    expect(classifyMove(cp(0), cp(-55), true)).toBe("inaccuracy");
    expect(classifyMove(cp(0), cp(-110), true)).toBe("inaccuracy");
    expect(classifyMove(cp(0), cp(-111), true)).toBe("mistake");
    expect(classifyMove(cp(0), cp(-168), true)).toBe("mistake");
    expect(classifyMove(cp(0), cp(-169), true)).toBe("blunder");
  });

  it("scores Black's moves from Black's side", () => {
    expect(classifyMove(cp(0), cp(169), false)).toBe("blunder");
    expect(classifyMove(cp(0), cp(-500), false)).toBeNull(); // good for Black
  });

  it("applies the mate rules", () => {
    expect(classifyMove(cp(0), mate(3), false)).toBe("blunder"); // Black now gets mated
    expect(classifyMove(cp(-800), mate(-2), true)).toBe("mistake"); // White was already lost
    expect(classifyMove(cp(-1200), mate(-2), true)).toBe("inaccuracy");
    expect(classifyMove(mate(2), cp(1200), true)).toBe("inaccuracy"); // mate lost, still winning
    expect(classifyMove(mate(2), cp(800), true)).toBe("mistake");
    expect(classifyMove(mate(2), cp(100), true)).toBe("blunder");
    expect(classifyMove(mate(2), mate(-4), true)).toBe("blunder");
    expect(classifyMove(mate(2), mate(4), true)).toBeNull(); // mate delayed: no class
    expect(classifyMove(mate(1), mate(0), true)).toBeNull(); // delivered mate
    expect(classifyMove(mate(-3), cp(-900), true)).toBeNull(); // escaped a mate
  });
});

describe("accuracy (ADR 0007)", () => {
  it("scores one move", () => {
    expect(moveAccuracy(50, 40)).toBeCloseTo(64.5798, 4);
    expect(moveAccuracy(80, 30)).toBeCloseTo(9.5278, 4);
    expect(moveAccuracy(10, 20)).toBe(100);
  });

  it("combines the weighted and harmonic means per player", () => {
    const blunder = gameAccuracy([cp(20), cp(-300), cp(-300), cp(-300), cp(-300)], true);
    expect(blunder.white).toBeCloseTo(39.1942, 4);
    expect(blunder.black).toBe(100);
    const longer = gameAccuracy([20, 30, 25, 35, 30, 40, 35, 45, 40, 50, 45, 600, -200, -200, -150, -160, -100, -120,
      -110, -130, -120, -125, -140].map(cp), true);
    expect(longer.white).toBeCloseTo(98.8176, 4);
    expect(longer.black).toBeCloseTo(95.7089, 4);
  });

  it("has no accuracy without a move", () => {
    expect(gameAccuracy([cp(0)], true)).toEqual({ white: null, black: null });
  });
});

describe("engine output", () => {
  it("reads the score from info lines", () => {
    expect(parseInfoScore("info depth 14 seldepth 20 multipv 1 score cp -37 nodes 1 pv e7e5")).toEqual(cp(-37));
    expect(parseInfoScore("info depth 9 score mate -3 pv h7h6")).toEqual(mate(-3));
    expect(parseInfoScore("info depth 14 score cp 40 lowerbound nodes 9")).toBeNull();
    expect(parseInfoScore("info depth 14 multipv 2 score cp 10")).toBeNull();
    expect(parseInfoScore("info string NNUE evaluation enabled")).toBeNull();
  });
});

describe("analyseGame", () => {
  // A fake engine: +30 cp for the side to move everywhere, except after Black's blunder 2...g5?? (mate in 1).
  const fake: Evaluator & { seen: string[] } = {
    seen: [],
    async analyse(fen) {
      this.seen.push(fen);
      if (fen.startsWith("rnbqkbnr/ppppp2p/5p2/6p1/3PP3/8")) return { score: { cp: null, mate: 1 }, best: "d1h5" };
      return { score: { cp: 30, mate: null }, best: "e2e4" };
    },
  };

  it("scores every position, from White's view, without searching the final mate", async () => {
    const progress: number[] = [];
    const result: GameAnalysis = await analyseGame("1. e4 f6 2. d4 g5 3. Qh5# 1-0", fake, {
      depth: 14, onProgress: (done) => progress.push(done),
    });
    expect(fake.seen).toHaveLength(5); // 6 positions, the mate is not searched
    expect(progress).toEqual([0, 1, 2, 3, 4, 5, 6]);
    expect(result.search_limit).toEqual({ depth: 14 });
    expect(result.plies.map((p) => [p.san, p.color])).toEqual([
      ["e4", "white"], ["f6", "black"], ["d4", "white"], ["g5", "black"], ["Qh5#", "white"]]);
    // Black to move scores +30 for Black, which is −30 from White's view.
    expect(result.plies[0].after).toEqual(cp(-30));
    expect(result.plies[3]).toMatchObject({ before: cp(-30), after: mate(1), class: "blunder" });
    expect(result.plies[4]).toMatchObject({ before: mate(1), after: mate(0), best_uci: "d1h5", class: null });
    expect(result.accuracy.black).toBeLessThan(result.accuracy.white!);
  });

  it("stops when cancelled", async () => {
    const abort = new AbortController();
    abort.abort();
    await expect(analyseGame("1. e4 e5", fake, { signal: abort.signal })).rejects.toThrow("cancelled");
  });
});

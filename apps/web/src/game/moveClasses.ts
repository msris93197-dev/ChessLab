// P16.02: the scoring rules of ADR 0007 (docs/decisions/0007-full-game-analysis-in-the-browser.md).
// Formulas from Lichess's open source, reimplemented (lila is AGPL-3.0; no code copied):
//   winning chances  scalachess core/src/main/scala/eval.scala (WinPercent)
//   move classes     lila modules/tree/src/main/Advice.scala
//   accuracy         lila modules/analyse/src/main/AccuracyPercent.scala
// The server computes the stored class and accuracy with the same rules (P16.03); these copies are for the page.

/** An engine score from White's point of view: exactly one of cp and mate is set.
 *  mate > 0: White mates in that many moves; mate < 0: Black does.
 *  mate = 0 only on a finished position: the side to move there has been checkmated. */
export type Score = { cp: number; mate: null } | { cp: null; mate: number };

export type MoveClass = "inaccuracy" | "mistake" | "blunder";

export const CP_CEILING = 1000;
const MULTIPLIER = 0.00368208;

const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x));

/** −1 … +1 for the side the centipawns belong to. Centipawns are clamped to ±1000 first. */
export function winningChances(cp: number): number {
  return 2 / (1 + Math.exp(-MULTIPLIER * clamp(cp, -CP_CEILING, CP_CEILING))) - 1;
}

/** 0 … 100. */
export function winPercent(cp: number): number {
  return 50 + 50 * winningChances(cp);
}

/** Centipawns from White's view for win %: any mate counts as ±1000. Needs the side to move for mate 0. */
export function whiteCp(score: Score, whiteToMove: boolean): number {
  if (score.mate === null) return score.cp;
  if (score.mate === 0) return whiteToMove ? -CP_CEILING : CP_CEILING;
  return score.mate > 0 ? CP_CEILING : -CP_CEILING;
}

/** The score seen by the side that just moved. After a move, mate 0 means that side delivered mate. */
function forMover(score: Score, moverWhite: boolean): Score {
  const sign = moverWhite ? 1 : -1;
  if (score.mate === null) return { cp: score.cp * sign, mate: null };
  return { cp: null, mate: score.mate === 0 ? 0 : score.mate * sign };
}

/** Classifies one move from the scores before and after it (both from White's view). null = no class. */
export function classifyMove(before: Score, after: Score, moverWhite: boolean): MoveClass | null {
  const b = forMover(before, moverWhite);
  const a = forMover(after, moverWhite);
  if (b.mate === null && a.mate === null) {
    const loss = winningChances(b.cp) - winningChances(a.cp);
    if (loss >= 0.3) return "blunder";
    if (loss >= 0.2) return "mistake";
    if (loss >= 0.1) return "inaccuracy";
    return null;
  }
  // Mate created: the mover had no mate against them and now gets mated.
  if (b.mate === null && a.mate !== null && a.mate < 0) {
    if (b.cp < -999) return "inaccuracy";
    if (b.cp < -700) return "mistake";
    return "blunder";
  }
  // Mate lost: the mover had a forced mate and no longer has one (mate 0 after = they delivered it).
  if (b.mate !== null && b.mate > 0 && !(a.mate !== null && a.mate >= 0)) {
    const cpAfter = a.mate === null ? a.cp : 0;
    if (cpAfter > 999) return "inaccuracy";
    if (cpAfter > 700) return "mistake";
    return "blunder";
  }
  return null; // mate kept, mate delayed, or escaping a mate: no class
}

/** Move accuracy 0 … 100 from the mover's win % before and after the move (includes Lichess's +1 bonus). */
export function moveAccuracy(winBefore: number, winAfter: number): number {
  if (winAfter >= winBefore) return 100;
  const raw = 103.1668100711649 * Math.exp(-0.04354415386753951 * (winBefore - winAfter)) - 3.166924740191411;
  return clamp(raw + 1, 0, 100);
}

function standardDeviation(xs: number[]): number { // population standard deviation
  const mean = xs.reduce((s, x) => s + x, 0) / xs.length;
  return Math.sqrt(xs.reduce((s, x) => s + (x - mean) ** 2, 0) / xs.length);
}

export type Accuracy = { white: number | null; black: number | null };

/** Game accuracy per player from the score of every position (the start position first, White's view).
 *  The mean of a volatility-weighted mean and the harmonic mean of that player's move accuracies. */
export function gameAccuracy(scores: Score[], whiteStarts: boolean): Accuracy {
  const n = scores.length;
  if (n < 2) return { white: null, black: null };
  const whiteToMove = (k: number) => (k % 2 === 0) === whiteStarts;
  const wp = scores.map((s, k) => winPercent(whiteCp(s, whiteToMove(k))));

  const size = clamp(Math.floor((n - 1) / 10), 2, 8);
  const first = wp.slice(0, size);
  const windows: number[][] = Array.from({ length: Math.max(0, Math.min(size, n) - 2) }, () => first);
  if (n <= size) windows.push(wp);
  else for (let k = 0; k + size <= n; k++) windows.push(wp.slice(k, k + size));
  const weights = windows.map((w) => clamp(standardDeviation(w), 0.5, 12));

  const per = { white: [] as [number, number][], black: [] as [number, number][] };
  for (let i = 0; i < n - 1 && i < weights.length; i++) {
    const white = whiteToMove(i);
    const before = white ? wp[i] : 100 - wp[i];
    const after = white ? wp[i + 1] : 100 - wp[i + 1];
    per[white ? "white" : "black"].push([moveAccuracy(before, after), weights[i]]);
  }
  const combine = (xs: [number, number][]) => {
    if (!xs.length) return null;
    const weighted = xs.reduce((s, [a, w]) => s + a * w, 0) / xs.reduce((s, [, w]) => s + w, 0);
    const harmonic = xs.length / xs.reduce((s, [a]) => s + 1 / Math.max(a, 1), 0); // ≥ 1 avoids dividing by 0
    return (weighted + harmonic) / 2;
  };
  return { white: combine(per.white), black: combine(per.black) };
}

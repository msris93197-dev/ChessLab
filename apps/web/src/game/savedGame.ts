import { Chess } from "chess.js";
import type { Side } from "./useChessGame";

const KEY = "chesslab.unfinishedGame";

/** `clock` (P15.12) is present only for timed games: the chosen minutes and the time you had left. */
export type SavedClock = { minutes: number; remainingMs: number };
export type SavedGame = { version: 1; moves: string[]; side: Side; opponentId: string; clock?: SavedClock; savedAt: string };

export function saveGame(game: Omit<SavedGame, "version" | "savedAt">): void {
  try {
    localStorage.setItem(KEY, JSON.stringify({ version: 1, ...game, savedAt: new Date().toISOString() }));
  } catch { /* private window or storage full: the game just isn't kept */ }
}

export function clearSavedGame(): void {
  try { localStorage.removeItem(KEY); } catch { /* ignore */ }
}

/** The saved game if it is valid AND unfinished; otherwise null (and bad data is removed). */
export function loadSavedGame(validOpponents: string[]): SavedGame | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const g = JSON.parse(raw);
    const ok = g?.version === 1 && (g.side === "w" || g.side === "b") && Array.isArray(g.moves)
      && g.moves.length > 0 && validOpponents.includes(g.opponentId)
      && (g.clock === undefined || (Number.isFinite(g.clock.minutes) && Number.isFinite(g.clock.remainingMs)
        && g.clock.remainingMs > 0 && g.clock.remainingMs <= g.clock.minutes * 60_000));
    if (!ok) throw new Error("unknown format");
    const chess = new Chess();
    for (const san of g.moves) chess.move(san); // throws on an illegal move
    if (chess.isGameOver()) throw new Error("finished");
    return g as SavedGame;
  } catch {
    clearSavedGame();
    return null;
  }
}

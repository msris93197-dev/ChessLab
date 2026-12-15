import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { StockfishEngine } from "../engine/stockfish";
import { AnalysisCancelled, analyseGame, type GameAnalysis } from "../game/analyseGame";

/** loaded: scores saved earlier; saved: just analysed and stored; not-saved: analysed, but the upload failed. */
export type Storage = "loaded" | "saved" | "not-saved";

export const STORAGE_NOTE: Record<Storage, string> = {
  loaded: "Scores saved with this game.",
  saved: "Scores saved with this game.",
  "not-saved": "The scores could not be saved, so they will be checked again next time.",
};

export type MoveAnalysisState =
  | { status: "idle" }
  | { status: "running"; done: number; total: number }
  | { status: "cancelled" }
  | { status: "failed"; message: string }
  | { status: "done"; result: GameAnalysis; storage: Storage };

const path = (gameId: string) => `/v1/games/${gameId}/move-evals`;

/** P16.02/P16.03: every move of a game, scored by the browser's own Stockfish worker (never the play engine).
 *  Saved scores are loaded first; otherwise the game is analysed and the scores uploaded. The server validates them
 *  and computes the move classes and accuracy, so the result shown is the server's. Cancel stops the worker at once. */
export function useMoveAnalysis(gameId: string, pgn: string | null) {
  const [state, setState] = useState<MoveAnalysisState>({ status: "idle" });
  const run = useRef<{ engine: StockfishEngine | null; abort: AbortController } | null>(null);

  const stop = useCallback(() => {
    if (!run.current) return;
    run.current.abort.abort();
    run.current.engine?.terminate(); // a search in progress ends now, not when it finishes
    run.current = null;
  }, []);

  // State changes only come from async callbacks, never synchronously from the effect.
  const launch = useCallback((fresh: boolean) => {
    if (!pgn) return;
    stop();
    const abort = new AbortController();
    const current: { engine: StockfishEngine | null; abort: AbortController } = { engine: null, abort };
    run.current = current;
    const live = () => !abort.signal.aborted;

    const analyse = async () => {
      current.engine = new StockfishEngine();
      const local = await analyseGame(pgn, current.engine, {
        signal: abort.signal,
        onProgress: (done, total) => { if (live()) setState({ status: "running", done, total }); },
      });
      current.engine.terminate();
      current.engine = null;
      const upload = {
        engine: local.engine,
        search_limit: local.search_limit,
        plies: local.plies.map((p) => ({ ply: p.ply, before: p.before, after: p.after, best_uci: p.best_uci })),
      };
      try {
        const stored = await api<GameAnalysis>(path(gameId), { method: "PUT", body: JSON.stringify(upload) });
        if (live()) setState({ status: "done", result: stored, storage: "saved" });
      } catch {
        if (live()) setState({ status: "done", result: local, storage: "not-saved" });
      }
    };

    const loadOrAnalyse = async () => {
      if (!fresh) {
        // 404 MOVE_EVALS_NOT_FOUND is the usual answer for a new game; on any other error, analyse anyway.
        const saved = await api<GameAnalysis>(path(gameId)).catch(() => null);
        if (saved) {
          if (live()) setState({ status: "done", result: saved, storage: "loaded" });
          return;
        }
      }
      if (live()) await analyse();
    };

    loadOrAnalyse().then(
      () => { if (run.current === current) run.current = null; },
      (e: unknown) => {
        if (!live() || e instanceof AnalysisCancelled) return;
        setState({ status: "failed", message: e instanceof Error ? e.message : "The engine stopped." });
        stop();
      },
    );
  }, [gameId, pgn, stop]);

  const start = useCallback(() => {
    setState({ status: "running", done: 0, total: 0 });
    launch(true);
  }, [launch]);

  const cancel = useCallback(() => {
    stop();
    setState({ status: "cancelled" });
  }, [stop]);

  useEffect(() => {
    launch(false); // the effect's job: load the saved scores or run the engine worker while the review is open
    return stop;
  }, [launch, stop]);

  return { state, start, cancel };
}

import { useCallback, useEffect, useRef, useState } from "react";
import { StockfishEngine } from "../engine/stockfish";
import { AnalysisCancelled, analyseGame, type GameAnalysis } from "../game/analyseGame";

export type MoveAnalysisState =
  | { status: "idle" }
  | { status: "running"; done: number; total: number }
  | { status: "cancelled" }
  | { status: "failed"; message: string }
  | { status: "done"; result: GameAnalysis };

/** P16.02: analyses every move of `pgn` with its own Stockfish worker (never the play engine), starting at once.
 *  The search runs in a Web Worker, so the page stays responsive. Cancel stops the worker immediately. */
export function useMoveAnalysis(pgn: string | null) {
  const [state, setState] = useState<MoveAnalysisState>({ status: "idle" });
  const run = useRef<{ engine: StockfishEngine; abort: AbortController } | null>(null);

  const stop = useCallback(() => {
    if (!run.current) return;
    run.current.abort.abort();
    run.current.engine.terminate(); // a search in progress ends now, not when it finishes
    run.current = null;
  }, []);

  // Starts the worker. State changes only come from its callbacks (the first progress report arrives at once).
  const launch = useCallback(() => {
    if (!pgn) return;
    stop();
    const engine = new StockfishEngine();
    const abort = new AbortController();
    run.current = { engine, abort };
    analyseGame(pgn, engine, {
      signal: abort.signal,
      onProgress: (done, total) => { if (!abort.signal.aborted) setState({ status: "running", done, total }); },
    }).then(
      (result) => {
        if (abort.signal.aborted) return;
        setState({ status: "done", result });
        stop();
      },
      (e: unknown) => {
        if (abort.signal.aborted || e instanceof AnalysisCancelled) return;
        setState({ status: "failed", message: e instanceof Error ? e.message : "The engine stopped." });
        stop();
      },
    );
  }, [pgn, stop]);

  const start = useCallback(() => {
    setState({ status: "running", done: 0, total: 0 });
    launch();
  }, [launch]);

  const cancel = useCallback(() => {
    stop();
    setState({ status: "cancelled" });
  }, [stop]);

  useEffect(() => {
    launch(); // the effect's job: run the engine worker while the review is open
    return stop;
  }, [launch, stop]);

  return { state, start, cancel };
}

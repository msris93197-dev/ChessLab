import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "../api/client";
import type { GameDetail } from "../api/types";
import { StockfishEngine } from "../engine/stockfish";
import { AnalysisCancelled, analyseGame, uploadBody } from "../game/analyseGame";
import { type BulkQueue, finishGame, loadQueue, newQueue, saveQueue } from "../game/bulkQueue";

export type BulkState =
    | { status: "idle" }
    | { status: "running"; queue: BulkQueue; position: number; positions: number }
    | { status: "paused"; queue: BulkQueue; message?: string } // stopped by Cancel, a reload or the engine; Continue resumes
    | { status: "done"; queue: BulkQueue };

/** P16.06: "Analyse all in this browser". Scores the given games one after another with ONE Stockfish worker, saves
 *  each game as soon as it is done (PUT …/move-evals?background=true, so its mistake check waits behind interactive
 *  work), and keeps the list of games still to do in localStorage. A game that cannot be loaded or saved is skipped
 *  and counted as failed; an engine failure pauses the run. */
export function useBulkAnalysis(onGameScored: (id: string) => void) {
    const [state, setState] = useState<BulkState>(() => {
        const saved = loadQueue();
        return saved ? { status: "paused", queue: saved } : { status: "idle" };
    });
    const run = useRef<{ abort: AbortController; engine: StockfishEngine } | null>(null);
    const scored = useRef(onGameScored);
    useEffect(() => {
        scored.current = onGameScored; // "latest ref": the loop always calls the newest callback
    });

    const stop = useCallback(() => {
        run.current?.abort.abort();
        run.current?.engine.terminate();
        run.current = null;
    }, []);
    useEffect(() => stop, [stop]); // leaving the page stops the engine; the saved queue stays for later

    const work = useCallback(async (start: BulkQueue) => {
        stop();
        const abort = new AbortController();
        const engine = new StockfishEngine();
        const current = { abort, engine };
        run.current = current;
        let queue = start;
        saveQueue(queue);
        try {
            while (queue.remaining.length > 0) {
                const id = queue.remaining[0];
                const now = queue;
                setState({ status: "running", queue: now, position: 0, positions: 0 });
                let ok = true;
                try {
                    const game = await api<GameDetail>(`/v1/games/${id}`);
                    const local = await analyseGame(game.pgn, engine, {
                        signal: abort.signal,
                        onProgress: (position, positions) => {
                            if (!abort.signal.aborted) setState({ status: "running", queue: now, position, positions });
                        },
                    });
                    await api(`/v1/games/${id}/move-evals?background=true`, { method: "PUT", body: JSON.stringify(uploadBody(local)) });
                    scored.current(id);
                } catch (e) {
                    if (abort.signal.aborted || e instanceof AnalysisCancelled) return; // Cancel: the queue is already saved
                    if (!(e instanceof ApiError)) {
                        // Not the server: the engine itself failed. Stop here; Continue starts a fresh engine.
                        setState({ status: "paused", queue, message: e instanceof Error ? e.message : "The engine stopped." });
                        return;
                    }
                    ok = false; // this game could not be loaded or saved: count it and go on with the next one
                }
                queue = finishGame(queue, id, ok);
                saveQueue(queue);
            }
            setState({ status: "done", queue });
        } finally {
            if (run.current === current) {
                engine.terminate();
                run.current = null;
            }
        }
    }, [stop]);

    const start = useCallback((ids: string[]) => { void work(newQueue(ids)); }, [work]);

    const resume = useCallback(() => {
        if (state.status === "paused") void work(state.queue);
    }, [state, work]);

    const cancel = useCallback(() => {
        stop();
        const saved = loadQueue();
        setState(saved ? { status: "paused", queue: saved } : { status: "idle" });
    }, [stop]);

    const clear = useCallback(() => {
        stop();
        saveQueue(null);
        setState({ status: "idle" });
    }, [stop]);

    return { state, start, resume, cancel, clear };
}

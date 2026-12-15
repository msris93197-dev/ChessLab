import { Cpu, Play, Trash2, X } from "lucide-react";
import { doneCount } from "../game/bulkQueue";
import type { BulkState } from "../hooks/useBulkAnalysis";
import { Button } from "./ui/Button";
import { Panel } from "./ui/Card";

const KEEP_OPEN = "Keep this tab open while it runs (another tab in front is fine). Each game is saved as soon as it is done, so you can stop at any time and continue later.";

const games = (n: number) => `${n} ${n === 1 ? "game" : "games"}`;

/** P16.06: the Games page's panel for "Analyse all in this browser". `unscored` = games without move scores. */
export function BulkAnalysisPanel({ state, unscored, onStart, onResume, onCancel, onClear }: {
    state: BulkState; unscored: string[]; onStart: () => void; onResume: () => void; onCancel: () => void; onClear: () => void;
}) {
    if (state.status === "idle" && unscored.length === 0) return null;
    return (
        <Panel title="Full analysis in this browser" className="mb-6">
            {state.status === "idle" && (
                <div className="flex flex-col gap-3">
                    <p className="text-sm">
                        {games(unscored.length)} {unscored.length === 1 ? "has" : "have"} no move scores yet. Your browser can score them
                        one after another with its own copy of Stockfish (about 10 seconds a game on a laptop), at no cost to anyone.
                    </p>
                    <p className="text-sm text-muted">{KEEP_OPEN}</p>
                    <div><Button size="sm" onClick={onStart}><Cpu aria-hidden="true" className="size-4" />Analyse all in this browser</Button></div>
                </div>
            )}
            {state.status === "running" && (
                <div className="flex flex-col gap-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <p aria-live="polite" className="text-sm">
                            Analysing game {doneCount(state.queue) + 1} of {state.queue.total}
                            {state.positions ? `: position ${state.position} of ${state.positions}` : "…"}
                        </p>
                        <Button variant="ghost" size="sm" onClick={onCancel}><X aria-hidden="true" className="size-4" />Cancel</Button>
                    </div>
                    <div role="progressbar" aria-label="Games analysed" aria-valuemin={0} aria-valuemax={state.queue.total}
                        aria-valuenow={doneCount(state.queue)} className="h-2 overflow-hidden rounded-full bg-panel">
                        <div className="h-full rounded-full bg-brand-500 transition-all"
                            style={{ width: `${Math.round((100 * doneCount(state.queue)) / state.queue.total)}%` }} />
                    </div>
                    <p className="text-sm text-muted">{KEEP_OPEN}</p>
                </div>
            )}
            {state.status === "paused" && (
                <div className="flex flex-col gap-3">
                    <p role="status" className="text-sm">
                        Stopped after {doneCount(state.queue)} of {games(state.queue.total)}; {state.queue.remaining.length} left.
                    </p>
                    {state.message && <p role="alert" className="text-sm text-danger">The engine stopped: {state.message}</p>}
                    <div className="flex flex-wrap gap-2">
                        <Button size="sm" onClick={onResume}><Play aria-hidden="true" className="size-4" />Continue</Button>
                        <Button variant="ghost" size="sm" onClick={onClear}><Trash2 aria-hidden="true" className="size-4" />Forget the rest</Button>
                    </div>
                </div>
            )}
            {state.status === "done" && (
                <p role="status" className="text-sm">
                    {state.queue.failed.length === 0
                        ? `Done: all ${games(state.queue.total)} analysed.`
                        : `Done: ${state.queue.total - state.queue.failed.length} of ${games(state.queue.total)} analysed. ${games(state.queue.failed.length)} could not be loaded or saved; open ${state.queue.failed.length === 1 ? "it" : "them"} to try again.`}
                </p>
            )}
        </Panel>
    );
}

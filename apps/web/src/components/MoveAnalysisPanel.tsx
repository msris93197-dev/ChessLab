import { RotateCcw, X } from "lucide-react";
import type { GameAnalysis } from "../game/analyseGame";
import type { MoveClass } from "../game/moveClasses";
import type { MoveAnalysisState, Storage } from "../hooks/useMoveAnalysis";
import { Button } from "./ui/Button";
import { Panel } from "./ui/Card";

const STORAGE: Record<Storage, string> = {
  loaded: "Saved with this game.",
  saved: "Saved with this game.",
  "not-saved": "Could not be saved, so they will be checked again next time.",
};

const LABELS: [MoveClass, string, string][] = [
  ["blunder", "blunder", "blunders"],
  ["mistake", "mistake", "mistakes"],
  ["inaccuracy", "inaccuracy", "inaccuracies"],
];

function summary(result: GameAnalysis, color: "white" | "black"): string {
  const moves = result.plies.filter((p) => p.color === color);
  const parts = LABELS.map(([cls, one, many]) => {
    const n = moves.filter((p) => p.class === cls).length;
    return `${n} ${n === 1 ? one : many}`;
  });
  const acc = result.accuracy[color];
  return `${parts.join(", ")}${acc === null ? "" : ` · accuracy ${Math.round(acc)}%`}`;
}

/** P16.02/P16.03: progress and a short result for the in-browser check of every move. P16.04 builds the full view. */
export function MoveAnalysisPanel({ state, playerColor, onCancel, onRestart }: {
  state: MoveAnalysisState; playerColor: "white" | "black"; onCancel: () => void; onRestart: () => void;
}) {
  if (state.status === "idle") return null;
  const restart = (
    <Button variant="secondary" size="sm" onClick={onRestart}><RotateCcw aria-hidden="true" className="size-4" />Check every move</Button>
  );
  return (
    <Panel title="Every move" className="mb-6 max-w-3xl">
      {state.status === "running" && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p aria-live="polite" className="text-sm">
              Checking every move in your browser{state.total ? `: position ${state.done} of ${state.total}` : "…"}
            </p>
            <Button variant="ghost" size="sm" onClick={onCancel}><X aria-hidden="true" className="size-4" />Cancel</Button>
          </div>
          <div role="progressbar" aria-label="Move check progress" aria-valuemin={0} aria-valuemax={state.total || 1}
            aria-valuenow={state.done} className="h-2 overflow-hidden rounded-full bg-panel">
            <div className="h-full rounded-full bg-brand-500 transition-all"
              style={{ width: `${state.total ? Math.round((100 * state.done) / state.total) : 0}%` }} />
          </div>
        </div>
      )}
      {state.status === "cancelled" && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p role="status" className="text-sm text-muted">Move check cancelled.</p>
          {restart}
        </div>
      )}
      {state.status === "failed" && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p role="alert" className="text-sm text-danger">The move check stopped: {state.message}</p>
          {restart}
        </div>
      )}
      {state.status === "done" && (
        <div role="status" className="flex flex-col gap-1 text-sm" data-testid="move-analysis-result">
          <p><span className="font-medium">You:</span> {summary(state.result, playerColor)}</p>
          <p className="text-muted">Opponent: {summary(state.result, playerColor === "white" ? "black" : "white")}</p>
          <p className="text-xs text-muted">
            All {state.result.plies.length} moves checked in your browser with {state.result.engine} at depth {state.result.search_limit.depth}.
            {" "}{STORAGE[state.storage]}
          </p>
        </div>
      )}
    </Panel>
  );
}

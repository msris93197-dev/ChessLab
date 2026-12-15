import { RotateCcw, X } from "lucide-react";
import type { MoveAnalysisState } from "../hooks/useMoveAnalysis";
import { Button } from "./ui/Button";
import { Panel } from "./ui/Card";

/** P16.02-P16.04: progress, Cancel and errors for the in-browser check of every move.
 *  When it is done the results are shown inside the review itself (ReviewView), so this panel disappears. */
export function MoveAnalysisPanel({ state, onCancel, onRestart }: {
  state: MoveAnalysisState; onCancel: () => void; onRestart: () => void;
}) {
  if (state.status === "idle" || state.status === "done") return null;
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
    </Panel>
  );
}

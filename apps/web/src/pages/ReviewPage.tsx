import { useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Review } from "../api/types";
import { PageHeader } from "../components/layout/PageHeader";
import { MoveAnalysisPanel } from "../components/MoveAnalysisPanel";
import { ReviewView } from "../components/ReviewView";
import { Card } from "../components/ui/Card";
import { ErrorState, Loading } from "../components/ui/Feedback";
import { coverageNote, STORAGE_NOTE, useMoveAnalysis } from "../hooks/useMoveAnalysis";
import { usePolling } from "../hooks/usePolling";

const FINAL = ["succeeded", "partial", "failed"];

export function ReviewPage() {
  const { gameId = "" } = useParams();
  // P16.02/P16.03: every move is also scored in the browser (or loaded if saved), while the server looks for named tactics.
  const [pgn, setPgn] = useState<string | null>(null);
  const moves = useMoveAnalysis(gameId, pgn);
  // P16.05: each time the server finishes checking another mistake, read the review again: it has new findings.
  const checked = moves.state.status === "done" ? moves.state.result.coverage?.checked ?? 0 : 0;
  const { data, error } = usePolling(
    () => api<Review>(`/v1/games/${gameId}/review`),
    (r) => FINAL.includes(r.analysis_state),
    `${gameId}:${checked}`,
  );
  if (data && data.pgn !== pgn) setPgn(data.pgn); // adjusting state while rendering: React re-renders at once
  const movePanel = <MoveAnalysisPanel state={moves.state} onCancel={moves.cancel} onRestart={moves.start} />;
  // P16.04: once every move is scored, the review itself shows accuracy, the graph and every mistake.
  const scored = moves.state.status === "done" ? moves.state : null;
  if (error && !data) return <ErrorState message={error.message} />;
  if (!data) return <Loading>Loading review…</Loading>;
  if (!FINAL.includes(data.analysis_state)) {
    const pct = data.positions_total ? Math.round((100 * data.positions_analyzed) / data.positions_total) : 0;
    return (
      <section>
        <PageHeader eyebrow="Review" title="Analysing your game…" />
        {movePanel}
        <Card className="max-w-xl p-6">
          <p aria-live="polite" className="text-sm">
            {data.positions_total ? `${data.positions_analyzed} of ${data.positions_total} positions checked.` : "Waiting for a worker."}
          </p>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-panel">
            <div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${pct}%` }} />
          </div>
          <p className="mt-4 text-sm text-muted">You can leave this page; the analysis continues and your results will be here when you come back.</p>
        </Card>
      </section>
    );
  }
  if (data.analysis_state === "failed") return <ErrorState message="Analysis of this game failed. Try again later, or analyse another game." />;
  return (
    <>
      <PageHeader eyebrow="Review" title="Game review"
        description="Verified findings show the move you played, the idea you missed and the engine line that proves it. Every move is also scored, with the best move for each mistake." />
      {movePanel}
      <ReviewView review={data} moves={scored?.result ?? null} movesNote={scored ? `${STORAGE_NOTE[scored.storage]} ${coverageNote(scored.result.coverage)}`.trim() : undefined} />
    </>
  );
}

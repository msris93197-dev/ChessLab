import { useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Review } from "../api/types";
import { PageHeader } from "../components/layout/PageHeader";
import { MoveAnalysisPanel } from "../components/MoveAnalysisPanel";
import { ReviewView } from "../components/ReviewView";
import { Card } from "../components/ui/Card";
import { ErrorState, Loading } from "../components/ui/Feedback";
import { useMoveAnalysis } from "../hooks/useMoveAnalysis";
import { usePolling } from "../hooks/usePolling";

const FINAL = ["succeeded", "partial", "failed"];

export function ReviewPage() {
  const { gameId = "" } = useParams();
  const { data, error } = usePolling(
    () => api<Review>(`/v1/games/${gameId}/review`),
    (r) => FINAL.includes(r.analysis_state),
    gameId,
  );
  // P16.02/P16.03: every move is also scored in the browser (or loaded if saved), while the server looks for named tactics.
  const moves = useMoveAnalysis(gameId, data?.pgn ?? null);
  const movePanel = data && (
    <MoveAnalysisPanel state={moves.state} playerColor={data.player_color} onCancel={moves.cancel} onRestart={moves.start} />
  );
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
      <PageHeader eyebrow="Review" title="Game review" description="Each finding shows the move you played, the fork you missed, and the engine line that proves it." />
      {movePanel}
      <ReviewView review={data} />
    </>
  );
}

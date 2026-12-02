import { useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Review } from "../api/types";
import { ReviewView } from "../components/ReviewView";
import { usePolling } from "../hooks/usePolling";

const FINAL = ["succeeded", "partial", "failed"];

export function ReviewPage() {
  const { gameId = "" } = useParams();
  const { data, error } = usePolling(
    () => api<Review>(`/v1/games/${gameId}/review`),
    (r) => FINAL.includes(r.analysis_state),
    gameId,
  );
  if (error && !data) return <p className="error" role="alert">{error.message}</p>;
  if (!data) return <p>Loading review…</p>;
  if (!FINAL.includes(data.analysis_state)) {
    return (
      <section>
        <h1>Analysing your game…</h1>
        <p aria-live="polite">
          {data.positions_total ? `${data.positions_analyzed} of ${data.positions_total} positions checked.` : "Waiting for a worker."}
        </p>
        <p>You can leave this page; the analysis continues and your results will be here when you come back.</p>
      </section>
    );
  }
  if (data.analysis_state === "failed") return <p className="error">Analysis failed. Please try again later.</p>;
  return <ReviewView review={data} />;
}
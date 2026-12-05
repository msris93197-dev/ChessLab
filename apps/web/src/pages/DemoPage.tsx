import { useEffect, useState } from "react";
import type { Review } from "../api/types";
import { PageHeader } from "../components/layout/PageHeader";
import { ReviewView } from "../components/ReviewView";
import { Alert, ErrorState, Loading } from "../components/ui/Feedback";

const BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8010";

export function DemoPage() {
  const [review, setReview] = useState<Review | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    // Public endpoint: no guest token needed, no engine or provider involved.
    fetch(`${BASE}/v1/demo/review`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setReview)
      .catch(() => setError("The sample review is unavailable right now."));
  }, []);
  if (error) return <ErrorState message={error} />;
  if (!review) return <Loading>Loading sample…</Loading>;
  return (
    <>
      <PageHeader eyebrow="Demo" title="Sample review" />
      <Alert tone="info" className="mb-6">Sample game. These findings come from a precomputed analysis, not from your games.</Alert>
      <ReviewView review={review} />
    </>
  );
}

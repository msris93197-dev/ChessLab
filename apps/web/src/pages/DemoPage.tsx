import { useEffect, useState } from "react";
import type { Review } from "../api/types";
import { ReviewView } from "../components/ReviewView";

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
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!review) return <p>Loading sample…</p>;
  return (
    <>
      <p className="banner">Sample game. These findings come from a precomputed analysis, not from your games.</p>
      <ReviewView review={review} />
    </>
  );
}
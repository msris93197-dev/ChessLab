import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, api } from "../api/client";
import type { Progress } from "../api/types";
import { BLIND_TEST_LENGTH } from "./PracticePage";

const pct = (v: number | null) => (v === null ? "–" : `${Math.round(v * 100)}%`);

export function ProgressPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<Progress | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Progress>("/v1/progress").then(setData).catch((e) => setError(e instanceof ApiError ? e.message : "Error"));
  }, []);
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p>Loading…</p>;
  return (
    <section>
      <h1>Your progress</h1>
      <p className="muted">{data.note}</p>
      <p>
        <button className="primary" onClick={() => navigate("/practice?mode=assessment&test=1")}>
          Take a blind test ({BLIND_TEST_LENGTH} puzzles)
        </button>{" "}
        <span className="muted">No theme, no hints: shows whether you spot the idea on your own.</span>
      </p>
      {data.concepts.map((c) => (
        <div key={c.concept} className="concept-card">
          <h2>{c.concept.replace("_", " ")}</h2>
          <p>
            Practice rating: <strong>{c.rating === null ? "not rated yet" : Math.round(c.rating)}</strong>
            {c.provisional && " (provisional)"} · based on {c.rating_attempts} exercises
          </p>
          <table>
            <thead><tr><th /><th>Attempts</th><th>First try, no hints</th><th>Avg. difficulty</th></tr></thead>
            <tbody>
              <tr><th scope="row">Labelled practice</th><td>{c.practice.attempts}</td>
                <td>{pct(c.practice.rate)}{c.practice.small_sample && " · small sample"}</td>
                <td>{c.practice.mean_puzzle_rating ? Math.round(c.practice.mean_puzzle_rating) : "–"}</td></tr>
              <tr><th scope="row">Blind assessment</th><td>{c.assessment.attempts}</td>
                <td>{pct(c.assessment.rate)}{c.assessment.small_sample && " · small sample"}</td>
                <td>{c.assessment.mean_puzzle_rating ? Math.round(c.assessment.mean_puzzle_rating) : "–"}</td></tr>
            </tbody>
          </table>
          <p>
            In your real games: {c.missed_in_games} missed in {c.games_analyzed} analysed games
            {c.missed_per_10_games !== null && ` (${c.missed_per_10_games.toFixed(1)} per 10 games)`}.
          </p>
        </div>
      ))}
    </section>
  );
}
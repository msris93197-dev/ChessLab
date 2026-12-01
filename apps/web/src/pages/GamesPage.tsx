import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api } from "../api/client";
import type { GameSummary } from "../api/types";

export function GamesPage() {
  const [games, setGames] = useState<GameSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<GameSummary[]>("/v1/games").then(setGames)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load games."));
  }, []);
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!games) return <p>Loading…</p>;
  if (games.length === 0) return <p>No games yet. <Link to="/play">Play one</Link> or <Link to="/import">import your history</Link>.</p>;
  return (
    <section>
      <h1>Your games</h1>
      <table className="games">
        <thead><tr><th>Source</th><th>White</th><th>Black</th><th>Result</th><th>Analysis</th><th /></tr></thead>
        <tbody>
          {games.map((g) => (
            <tr key={g.id}>
              <td>{g.source}</td><td>{g.white_name}</td><td>{g.black_name}</td><td>{g.result}</td>
              <td>{g.analysis_state ?? "queued"}</td>
              <td><Link to={`/review/${g.id}`}>Review</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, post } from "../api/client";
import type { ImportRun } from "../api/types";
import { usePolling } from "../hooks/usePolling";

const DONE = ["succeeded", "failed", "cancelled"];

export function ImportPage() {
  const [username, setUsername] = useState("");
  const [maxGames, setMaxGames] = useState(50);
  const [importId, setImportId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [upload, setUpload] = useState<string | null>(null);

  async function start(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const run = await post<ImportRun>("/v1/imports", { provider: "lichess", username, max_games: maxGames });
      setImportId(run.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start the import.");
    }
  }

  async function uploadPgn(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      const r = await api<{ accepted: number; duplicates: number; errors: { game: number; error: string }[] }>(
        "/v1/imports/pgn", { method: "POST", body: form });
      setUpload(`${r.accepted} games accepted, ${r.duplicates} duplicates, ${r.errors.length} rejected.` +
        (r.errors.length ? ` First problem: game ${r.errors[0].game}: ${r.errors[0].error}` : ""));
    } catch (err) {
      setUpload(err instanceof ApiError ? err.message : "Upload failed.");
    }
  }

  return (
    <section className="import">
      <h1>Analyse your games</h1>
      <form onSubmit={start}>
        <label>Lichess username <input value={username} onChange={(e) => setUsername(e.target.value)}
          pattern="[A-Za-z0-9_\-]{2,30}" required /></label>
        <label>How many recent games <input type="number" min={1} max={200} value={maxGames}
          onChange={(e) => setMaxGames(Number(e.target.value))} /></label>
        <button className="primary" disabled={!!importId}>Import</button>
        <p className="muted">We read public games only. Entering a username does not prove you own the account.</p>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {importId && <ImportProgress id={importId} />}

      <h2>Or upload a PGN file</h2>
      <form onSubmit={uploadPgn}>
        <input type="file" name="file" accept=".pgn,text/plain" required />
        <label>Your name in the PGN (optional) <input name="player_name" maxLength={40} /></label>
        <label>Or your colour
          <select name="player_color" defaultValue="auto">
            <option value="auto">Detect from name</option><option value="white">White</option><option value="black">Black</option>
          </select>
        </label>
        <button>Upload</button>
      </form>
      {upload && <p aria-live="polite">{upload}</p>}
    </section>
  );
}

function ImportProgress({ id }: { id: string }) {
  const { data } = usePolling(() => api<ImportRun>(`/v1/imports/${id}`),
    (r) => DONE.includes(r.state) && r.analyzed >= r.eligible, id, 2000);
  if (!data) return <p>Starting…</p>;
  const cancel = () => data.job_id && post(`/v1/jobs/${data.job_id}/cancel`);
  return (
    <div className="progress-box" aria-live="polite">
      <p>Status: {data.state}{data.error_code ? ` (${data.error_code})` : ""}</p>
      <ul>
        <li>Fetched: {data.fetched}</li>
        <li>Eligible: {data.eligible} · Excluded: {data.excluded}</li>
        <li>Analysed: {data.analyzed} of {data.eligible}</li>
      </ul>
      {data.state === "running" && <button onClick={cancel}>Cancel import</button>}
      {data.analyzed > 0 && <Link to="/games">See analysed games →</Link>}
    </div>
  );
}
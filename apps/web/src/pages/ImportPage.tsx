import { ArrowRight, CloudDownload, FileUp, X } from "lucide-react";
import { type FormEvent, useState } from "react";
import { ApiError, api, post } from "../api/client";
import type { ImportRun } from "../api/types";
import { PageHeader } from "../components/layout/PageHeader";
import { Button, ButtonLink } from "../components/ui/Button";
import { Panel } from "../components/ui/Card";
import { Alert, Badge, Loading, Stat } from "../components/ui/Feedback";
import { Input } from "../components/ui/Input";
import { fieldClasses } from "../components/ui/styles";
import { Select } from "../components/ui/Select";
import { usePolling } from "../hooks/usePolling";
import { cn } from "../lib/cn";

const DONE = ["succeeded", "failed", "cancelled"];

export function ImportPage() {
  const [provider, setProvider] = useState<"lichess" | "chesscom">("lichess");
  const [username, setUsername] = useState("");
  const [maxGames, setMaxGames] = useState(50);
  const [importId, setImportId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [upload, setUpload] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  async function start(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const run = await post<ImportRun>("/v1/imports", { provider, username, max_games: maxGames });
      setImportId(run.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not start the import.");
    }
  }

  async function uploadPgn(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setUploading(true);
    try {
      const r = await api<{ accepted: number; duplicates: number; errors: { game: number; error: string }[] }>(
        "/v1/imports/pgn", { method: "POST", body: form });
      setUpload(`${r.accepted} games accepted, ${r.duplicates} duplicates, ${r.errors.length} rejected.` +
        (r.errors.length ? ` First problem: game ${r.errors[0].game}: ${r.errors[0].error}` : ""));
    } catch (err) {
      setUpload(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  return (
    <section>
      <PageHeader eyebrow="Import" title="Analyse your games"
        description="Bring in recent games; every one is checked by Stockfish in the background. You can leave the page while it runs." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="From Lichess or Chess.com">
          <form onSubmit={start} className="flex flex-col gap-4">
            <Select label="Site" value={provider} onChange={(e) => setProvider(e.target.value as "lichess" | "chesscom")}
              disabled={!!importId}>
              <option value="lichess">Lichess</option>
              <option value="chesscom">Chess.com</option>
            </Select>
            <Input label={provider === "lichess" ? "Lichess username" : "Chess.com username"} value={username} onChange={(e) => setUsername(e.target.value)}
              pattern="[A-Za-z0-9_\-]{2,30}" required autoComplete="off" />
            <Input label="How many recent games" type="number" min={1} max={200} value={maxGames}
              onChange={(e) => setMaxGames(Number(e.target.value))} hint="Up to 200." />
            <Button type="submit" disabled={!!importId} className="self-start">
              <CloudDownload aria-hidden="true" className="size-4" />Import
            </Button>
            <p className="text-xs text-muted">We read public games only. Entering a username does not prove you own the account.</p>
          </form>
          {error && <Alert className="mt-4">{error}</Alert>}
          {importId && <ImportProgress id={importId} />}
        </Panel>

        <Panel title="Or upload a PGN file">
          <form onSubmit={uploadPgn} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="pgn-file" className="text-sm font-medium">PGN file</label>
              <input id="pgn-file" type="file" name="file" accept=".pgn,text/plain" required
                className={cn(fieldClasses, "h-auto py-2 file:mr-3 file:cursor-pointer file:rounded-md file:border-0 file:bg-raised file:px-3 file:py-1.5 file:text-sm file:text-ink")} />
              <p className="text-xs text-muted">Up to 2 MB.</p>
            </div>
            <Input label="Your name in the PGN (optional)" name="player_name" maxLength={40} />
            <Select label="Or your colour" name="player_color" defaultValue="auto">
              <option value="auto">Detect from name</option><option value="white">White</option><option value="black">Black</option>
            </Select>
            <Button type="submit" variant="secondary" loading={uploading} className="self-start">
              <FileUp aria-hidden="true" className="size-4" />Upload
            </Button>
          </form>
          {upload && <p aria-live="polite" className="mt-4 rounded-lg border border-line bg-panel px-4 py-3 text-sm">{upload}</p>}
        </Panel>
      </div>
    </section>
  );
}

function ImportProgress({ id }: { id: string }) {
  const { data } = usePolling(() => api<ImportRun>(`/v1/imports/${id}`),
    (r) => DONE.includes(r.state) && r.analyzed >= r.eligible, id, 2000);
  if (!data) return <Loading>Starting…</Loading>;
  const cancel = () => data.job_id && post(`/v1/jobs/${data.job_id}/cancel`);
  const pct = data.eligible ? Math.round((100 * data.analyzed) / data.eligible) : 0;
  return (
    <div className="mt-5 border-t border-line pt-5" aria-live="polite">
      <div className="flex items-center justify-between">
        <p className="text-sm">Status: <Badge tone={data.state === "failed" ? "danger" : data.state === "succeeded" ? "brand" : "accent"}>
          {data.state}{data.error_code ? ` (${data.error_code})` : ""}</Badge></p>
        {(data.state === "running" || data.state === "queued") && <Button variant="ghost" size="sm" onClick={cancel}><X aria-hidden="true" className="size-4" />Cancel import</Button>}
      </div>
      <div className="mt-4 grid grid-cols-3 gap-3">
        <Stat label="Fetched" value={data.fetched} />
        <Stat label="Eligible" value={data.eligible} note={`Excluded: ${data.excluded}`} />
        <Stat label="Analysed" value={data.analyzed} note={`of ${data.eligible}`} />
      </div>
      <div className="mt-4 h-2 overflow-hidden rounded-full bg-panel">
        <div className="h-full rounded-full bg-brand-500 transition-all" style={{ width: `${pct}%` }} />
      </div>
      {data.analyzed > 0 && (
        <ButtonLink to="/games" variant="secondary" size="sm" className="mt-4">See analysed games<ArrowRight aria-hidden="true" className="size-4" /></ButtonLink>
      )}
    </div>
  );
}

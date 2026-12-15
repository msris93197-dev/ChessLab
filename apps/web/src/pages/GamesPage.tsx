import { ArrowRight, Library, Swords, Upload } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api } from "../api/client";
import type { GameSummary } from "../api/types";
import { BulkAnalysisPanel } from "../components/BulkAnalysisPanel";
import { PageHeader } from "../components/layout/PageHeader";
import { ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Badge, EmptyState, ErrorState, Loading } from "../components/ui/Feedback";
import { useBulkAnalysis } from "../hooks/useBulkAnalysis";

function stateTone(state: string | null) {
  if (state === "succeeded") return "brand" as const;
  if (state === "failed") return "danger" as const;
  if (state === "partial") return "accent" as const;
  return "neutral" as const;
}

const SOURCE_LABELS: Record<string, string> = { lichess: "Lichess", chesscom: "Chess.com", pgn: "PGN", played: "Played here" };

export function GamesPage() {
  const [games, setGames] = useState<GameSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<GameSummary[]>("/v1/games").then(setGames)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load games."));
  }, []);
  // P16.06: score games in this browser, one after another; the list shows each one as soon as it is saved.
  const markScored = useCallback((id: string) => {
    setGames((list) => list && list.map((g) => (g.id === id ? { ...g, moves_scored: true } : g)));
  }, []);
  const bulk = useBulkAnalysis(markScored);
  if (error) return <ErrorState message={error} />;
  if (!games) return <Loading />;
  if (games.length === 0) {
    return (
      <EmptyState level={1} icon={Library} title="No games yet" description="Play one against the engine, or import your recent games to start the analysis."
        action={<>
          <ButtonLink to="/play"><Swords aria-hidden="true" className="size-4" />Play one</ButtonLink>
          <ButtonLink to="/import" variant="secondary"><Upload aria-hidden="true" className="size-4" />Import your history</ButtonLink>
        </>} />
    );
  }
  return (
    <section>
      <PageHeader eyebrow="Library" title="Your games" description={`${games.length} ${games.length === 1 ? "game" : "games"} in this browser.`}
        actions={<ButtonLink to="/import" variant="secondary" size="sm"><Upload aria-hidden="true" className="size-4" />Import more</ButtonLink>} />
      <BulkAnalysisPanel state={bulk.state} unscored={games.filter((g) => !g.moves_scored).map((g) => g.id)}
        onStart={() => bulk.start(games.filter((g) => !g.moves_scored).map((g) => g.id))}
        onResume={bulk.resume} onCancel={bulk.cancel} onClear={bulk.clear} />
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-sm">
          <thead>
            <tr className="border-b border-line bg-panel text-left text-xs tracking-[0.12em] text-muted uppercase">
              {["Source", "White", "Black", "Result", "Analysis", "Every move"].map((h) => <th key={h} className="px-4 py-3 font-semibold">{h}</th>)}
              <th className="px-4 py-3"><span className="sr-only">Open</span></th>
            </tr>
          </thead>
          <tbody>
            {games.map((g) => (
              <tr key={g.id} className="border-b border-line/70 last:border-0 hover:bg-raised/60">
                <td className="px-4 py-3"><Badge>{SOURCE_LABELS[g.source] ?? g.source}</Badge></td>
                <td className="px-4 py-3">{g.white_name}</td>
                <td className="px-4 py-3">{g.black_name}</td>
                <td className="px-4 py-3 font-mono">{g.result}</td>
                <td className="px-4 py-3"><Badge tone={stateTone(g.analysis_state)}>{g.analysis_state ?? "queued"}</Badge></td>
                <td className="px-4 py-3"><Badge tone={g.moves_scored ? "brand" : "neutral"}>{g.moves_scored ? "scored" : "not yet"}</Badge></td>
                <td className="px-4 py-3 text-right">
                  <Link to={`/review/${g.id}`} className="inline-flex items-center gap-1 font-medium no-underline">
                    Review<ArrowRight aria-hidden="true" className="size-4" />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </section>
  );
}

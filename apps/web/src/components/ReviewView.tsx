import { Chess } from "chess.js";
import { ChevronLeft, ChevronRight, Crosshair, Target } from "lucide-react";
import { useMemo, useState } from "react";
import { Chessboard } from "react-chessboard";
import { useNavigate } from "react-router-dom";
import { ApiError, post } from "../api/client";
import type { Evidence, PracticeSession, Review } from "../api/types";
import { positionsFromPgn } from "../game/chessHelpers";
import { cn } from "../lib/cn";
import { boardTheme } from "./board";
import { MoveList } from "./MoveList";
import { Button } from "./ui/Button";
import { Panel } from "./ui/Card";
import { Alert, Badge } from "./ui/Feedback";

type Arrow = [string, string, string];

/** Shared by the private review page and the public demo. Shows evidence, never invented prose. */
export function ReviewView({ review }: { review: Review }) {
  const navigate = useNavigate();
  const { positions, sans } = useMemo(() => positionsFromPgn(review.pgn), [review.pgn]);
  const [ply, setPly] = useState(review.findings[0]?.ply ?? 0);
  const [active, setActive] = useState<Evidence | null>(review.findings[0] ?? null);
  const [lineStep, setLineStep] = useState(0); // 0 = show the position before the missed move
  const [error, setError] = useState<string | null>(null);

  const fen = active && lineStep > 0 ? fenAfterLine(active, lineStep) : positions[ply];
  const arrows: Arrow[] = active && active.ply === ply && lineStep === 0
    ? [[active.actual_uci.slice(0, 2), active.actual_uci.slice(2, 4), "rgb(224, 115, 95)"],
      [active.candidate_uci.slice(0, 2), active.candidate_uci.slice(2, 4), "rgb(132, 194, 124)"]]
    : [];

  function selectFinding(f: Evidence) {
    setActive(f);
    setPly(f.ply);
    setLineStep(0);
  }

  async function practice(f: Evidence) {
    if (review.is_demo) return navigate(`/practice?concept=${encodeURIComponent(f.concept)}`);
    try {
      const s = await post<PracticeSession>("/v1/practice/sessions", { evidence_id: f.id, concept: f.concept });
      navigate(`/practice/${s.session_id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not start practice.");
    }
  }

  return (
    <section className="grid gap-6 lg:grid-cols-[minmax(0,600px)_minmax(0,1fr)]">
      <div className="w-full max-w-[600px]">
        <Chessboard id="review-board" position={fen} arePiecesDraggable={false} customArrows={arrows as never}
          boardOrientation={review.player_color} {...boardTheme} />
        <div className="mt-3 flex items-center gap-2">
          <Button variant="secondary" size="icon" aria-label="Previous move"
            onClick={() => { setLineStep(0); setPly(Math.max(0, ply - 1)); }}><ChevronLeft aria-hidden="true" className="size-5" /></Button>
          <Button variant="secondary" size="icon" aria-label="Next move"
            onClick={() => { setLineStep(0); setPly(Math.min(positions.length - 1, ply + 1)); }}><ChevronRight aria-hidden="true" className="size-5" /></Button>
          <span className="ml-2 flex items-center gap-3 text-xs text-muted">
            <span className="flex items-center gap-1.5"><span aria-hidden="true" className="h-0.5 w-4 rounded bg-danger" />played</span>
            <span className="flex items-center gap-1.5"><span aria-hidden="true" className="h-0.5 w-4 rounded bg-success" />missed idea / capture</span>
          </span>
        </div>
      </div>

      <div className="flex flex-col gap-4">
        <Panel title="Analysis">
          <p className="text-sm text-muted">
            Analysed {review.positions_analyzed} of {review.positions_total} of your moves
            {review.engine ? ` with ${review.engine}` : ""} · pipeline {review.pipeline_version}
            {review.analysis_state === "partial" && " · partial analysis"}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Badge tone={review.findings.length ? "accent" : "brand"}>
              {review.findings.length} {review.findings.length === 1 ? "finding" : "findings"}
            </Badge>
            {review.analysis_state === "partial" && <Badge tone="danger">partial</Badge>}
          </div>
        </Panel>

        <Panel title="Findings">
          {review.findings.length === 0 && review.analysis_state === "succeeded" && (
            <p className="text-sm text-muted">No verified mistakes of the kinds ChessLab checks (knight forks, hanging pieces)</p>
          )}
          <ol className="flex flex-col gap-2">
            {review.findings.map((f) => (
              <li key={f.id} className={cn("rounded-lg border transition-colors",
                f.id === active?.id ? "border-brand-600 bg-brand-50/60" : "border-line bg-panel")}>
                <button className="flex w-full cursor-pointer items-center gap-3 px-3 py-2.5 text-left text-sm" onClick={() => selectFinding(f)}>
                  <Crosshair aria-hidden="true" className={cn("size-4 shrink-0", f.id === active?.id ? "text-brand-400" : "text-muted")} />
                  <span className="min-w-0 flex-1 font-medium">Move {Math.floor(f.ply / 2) + 1}: {f.concept === "hanging_piece" ? `left a piece hanging to ${f.candidate_san}` : `missed ${f.candidate_san}`}</span>
                  <Badge tone="brand">{f.concept === "hanging_piece" ? "Hanging piece" : "Knight fork"}</Badge>
                </button>
                {f.id === active?.id && (
                  <div className="border-t border-line px-3 pt-3 pb-3.5">
                    <p className="text-sm leading-relaxed">{f.explanation}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-1">
                      <span className="mr-1 text-xs font-semibold tracking-[0.12em] text-muted uppercase">Line</span>
                      {f.line_san.map((san, i) => (
                        <button key={i} onClick={() => setLineStep(i + 1)}
                          className={cn("cursor-pointer rounded px-1.5 py-0.5 font-mono text-sm transition-colors",
                            lineStep === i + 1 ? "bg-brand-500 text-surface" : "text-ink hover:bg-ink/5")}>{san}</button>
                      ))}
                    </div>
                    <Button size="sm" className="mt-4" onClick={() => practice(f)}>
                      <Target aria-hidden="true" className="size-4" />Practice this idea
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ol>
          {error && <Alert className="mt-3">{error}</Alert>}
        </Panel>

        <Panel title="Moves">
          <MoveList sans={sans} current={ply - 1} onSelect={(p) => { setLineStep(0); setPly(p + 1); }}
            highlight={review.findings.map((f) => f.ply)} />
        </Panel>
      </div>
    </section>
  );
}

function fenAfterLine(f: Evidence, steps: number): string {
  // Replays the stored, verified line from the position before the missed move.
  const chess = new Chess(f.fen_before);
  for (const uci of f.line_uci.slice(0, steps)) {
    chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  }
  return chess.fen();
}

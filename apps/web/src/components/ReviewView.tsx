import { Chess } from "chess.js";
import { ChevronLeft, ChevronRight, Crosshair, Target } from "lucide-react";
import { useMemo, useState } from "react";
import { Chessboard } from "react-chessboard";
import { useNavigate } from "react-router-dom";
import { ApiError, post } from "../api/client";
import type { Evidence, PracticeSession, Review } from "../api/types";
import type { GameAnalysis } from "../game/analyseGame";
import { positionsFromPgn } from "../game/chessHelpers";
import { conceptLabel, findingSummary, PRACTICE_CONCEPTS } from "../game/concepts";
import type { MoveClass } from "../game/moveClasses";
import { CLASS_LABEL, countClasses, formatScore, MARK, moveLabel, sanOf } from "../game/moveMarks";
import { cn } from "../lib/cn";
import { boardTheme } from "./board";
import { EvalGraph } from "./EvalGraph";
import { MoveList } from "./MoveList";
import { Button } from "./ui/Button";
import { Panel } from "./ui/Card";
import { Alert, Badge } from "./ui/Feedback";

type Arrow = [string, string, string];

const PLAYED = "rgb(224, 115, 95)";
const BEST = "rgb(132, 194, 124)";
const arrow = (uci: string, colour: string): Arrow => [uci.slice(0, 2), uci.slice(2, 4), colour];

/** Shared by the private review page and the public demo. Shows evidence, never invented prose.
 *  P16.04: with `moves` (every move scored, ADR 0007) it also shows accuracy, a graph and every mistake. */
export function ReviewView({ review, moves = null, movesNote }: { review: Review; moves?: GameAnalysis | null; movesNote?: string }) {
  const navigate = useNavigate();
  const { positions, sans } = useMemo(() => positionsFromPgn(review.pgn), [review.pgn]);
  const [ply, setPly] = useState(review.findings[0]?.ply ?? 0);
  const [active, setActive] = useState<Evidence | null>(review.findings[0] ?? null);
  const [lineStep, setLineStep] = useState(0); // 0 = show the position before the missed move
  const [focus, setFocus] = useState<number | null>(null); // a classified move whose best move is shown
  const [error, setError] = useState<string | null>(null);

  const whiteStarts = useMemo(() => new Chess(positions[0]).turn() === "w", [positions]);
  const marks = useMemo(() => {
    const out: Record<number, MoveClass> = {};
    for (const p of moves?.plies ?? []) if (p.class) out[p.ply] = p.class;
    return out;
  }, [moves]);
  const focused = focus !== null && moves ? moves.plies[focus] ?? null : null;

  let fen = positions[ply];
  let arrows: Arrow[] = [];
  if (active && lineStep > 0) {
    fen = fenAfterLine(active, lineStep);
  } else if (focused) {
    fen = positions[focused.ply]; // the position before the mistake, with the move played and the best move
    arrows = [arrow(focused.uci, PLAYED)];
    if (focused.best_uci && focused.best_uci !== focused.uci) arrows.push(arrow(focused.best_uci, BEST));
  } else if (active && active.ply === ply) {
    arrows = [arrow(active.actual_uci, PLAYED), arrow(active.candidate_uci, BEST)];
  }

  function selectFinding(f: Evidence) {
    setActive(f);
    setPly(f.ply);
    setLineStep(0);
    setFocus(null);
  }

  function selectMove(p: number) {
    setLineStep(0);
    setPly(p + 1);
    setFocus(marks[p] ? p : null);
  }

  function step(to: number) {
    setLineStep(0);
    setFocus(null);
    setPly(Math.min(positions.length - 1, Math.max(0, to)));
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
      <div className="flex w-full max-w-[600px] flex-col gap-3">
        <Chessboard id="review-board" position={fen} arePiecesDraggable={false} customArrows={arrows as never}
          boardOrientation={review.player_color} {...boardTheme} />
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="icon" aria-label="Previous move" onClick={() => step(ply - 1)}>
            <ChevronLeft aria-hidden="true" className="size-5" />
          </Button>
          <Button variant="secondary" size="icon" aria-label="Next move" onClick={() => step(ply + 1)}>
            <ChevronRight aria-hidden="true" className="size-5" />
          </Button>
          <span className="ml-2 flex items-center gap-3 text-xs text-muted">
            <span className="flex items-center gap-1.5"><span aria-hidden="true" className="h-0.5 w-4 rounded bg-danger" />played</span>
            <span className="flex items-center gap-1.5"><span aria-hidden="true" className="h-0.5 w-4 rounded bg-success" />best move / missed idea</span>
          </span>
        </div>
        {moves && (
          <EvalGraph result={moves} positions={positions} current={focus ?? (ply > 0 ? ply - 1 : null)} onSelect={selectMove}
            whiteStarts={whiteStarts} />
        )}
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
            <p className="text-sm text-muted">No verified mistakes of the kinds ChessLab checks (forks, pins, skewers, discovered attacks, mates, hanging pieces)</p>
          )}
          <ol className="flex flex-col gap-2">
            {review.findings.map((f) => (
              <li key={f.id} className={cn("rounded-lg border transition-colors",
                f.id === active?.id ? "border-brand-600 bg-brand-50/60" : "border-line bg-panel")}>
                <button className="flex w-full cursor-pointer items-center gap-3 px-3 py-2.5 text-left text-sm" onClick={() => selectFinding(f)}>
                  <Crosshair aria-hidden="true" className={cn("size-4 shrink-0", f.id === active?.id ? "text-brand-400" : "text-muted")} />
                  <span className="min-w-0 flex-1 font-medium">Move {Math.floor(f.ply / 2) + 1}: {findingSummary(f)}</span>
                  <Badge tone="brand">{conceptLabel(f.concept)}</Badge>
                </button>
                {f.id === active?.id && (
                  <div className="border-t border-line px-3 pt-3 pb-3.5">
                    <p className="text-sm leading-relaxed">{f.explanation}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-1">
                      <span className="mr-1 text-xs font-semibold tracking-[0.12em] text-muted uppercase">Line</span>
                      {f.line_san.map((san, i) => (
                        <button key={i} onClick={() => { setFocus(null); setLineStep(i + 1); }}
                          className={cn("cursor-pointer rounded px-1.5 py-0.5 font-mono text-sm transition-colors",
                            lineStep === i + 1 ? "bg-brand-500 text-surface" : "text-ink hover:bg-ink/5")}>{san}</button>
                      ))}
                    </div>
                    {PRACTICE_CONCEPTS.has(f.concept) && (
                      <Button size="sm" className="mt-4" onClick={() => practice(f)}>
                        <Target aria-hidden="true" className="size-4" />Practice this idea
                      </Button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ol>
          {error && <Alert className="mt-3">{error}</Alert>}
        </Panel>

        {moves && (
          <Panel title="Every move">
            <div className="grid gap-3 sm:grid-cols-2" data-testid="accuracy">
              {(["white", "black"] as const).map((color) => {
                const counts = countClasses(moves, color);
                const accuracy = moves.accuracy[color];
                return (
                  <div key={color} className="rounded-lg border border-line bg-panel px-4 py-3">
                    <p className="text-xs font-semibold tracking-[0.12em] text-muted uppercase">
                      {color === review.player_color ? "You" : "Opponent"} ({color})
                    </p>
                    <p className="mt-1 font-mono text-2xl tabular-nums">{accuracy === null ? "–" : `${Math.round(accuracy)}%`}</p>
                    <p className="text-xs text-muted">accuracy</p>
                    <p className="mt-2 text-sm">
                      {counts.blunder} {counts.blunder === 1 ? "blunder" : "blunders"} · {counts.mistake} {counts.mistake === 1 ? "mistake" : "mistakes"} ·{" "}
                      {counts.inaccuracy} {counts.inaccuracy === 1 ? "inaccuracy" : "inaccuracies"}
                    </p>
                  </div>
                );
              })}
            </div>
            {focused?.class && (
              <div className="mt-3 rounded-lg border border-line bg-raised px-3 py-2.5 text-sm" role="status" data-testid="move-details">
                <p className="font-medium">
                  {moveLabel(focused.ply, focused.color, whiteStarts)} {focused.san}{MARK[focused.class]} {CLASS_LABEL[focused.class].toLowerCase()}
                </p>
                <p className="mt-1 text-muted">
                  Score after the move: <span className="font-mono text-ink">{formatScore(focused.after)}</span>.
                  {focused.best_uci && (
                    <> Best was <span className="font-mono text-ink">{sanOf(positions[focused.ply], focused.best_uci)}</span>{" "}
                      (<span className="font-mono">{formatScore(focused.best_score)}</span>).</>
                  )}
                </p>
                {moves.coverage && focused.color === review.player_color && (focused.class !== "inaccuracy" || focused.tactic) && (
                  <p className="mt-1" data-testid="mistake-tactic">
                    {focused.tactic ? (
                      <>Tactic: <span className="font-medium">{conceptLabel(focused.tactic)}</span>. The finding above shows the line that proves it.</>
                    ) : focused.checked ? (
                      <>No pattern identified: the engine prefers{" "}
                        <span className="font-mono">{focused.best_uci ? sanOf(positions[focused.ply], focused.best_uci) : "another move"}</span>.</>
                    ) : (
                      <span className="text-muted">Looking for the tactic behind this move…</span>
                    )}
                  </p>
                )}
                <p className="mt-1 text-xs text-muted">Scores are from White's point of view, in pawns.</p>
              </div>
            )}
            <p className="mt-3 text-xs text-muted">
              Click a marked move (?! inaccuracy, ? mistake, ?? blunder) or a point on the graph to see the best move.
              {movesNote ? ` ${movesNote}` : ""}
            </p>
          </Panel>
        )}

        <Panel title="Moves">
          <MoveList sans={sans} current={ply - 1} onSelect={selectMove} highlight={review.findings.map((f) => f.ply)} marks={marks} />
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

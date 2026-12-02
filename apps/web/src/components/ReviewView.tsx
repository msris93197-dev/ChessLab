import { Chess } from "chess.js";
import { useMemo, useState } from "react";
import { Chessboard } from "react-chessboard";
import { useNavigate } from "react-router-dom";
import { ApiError, post } from "../api/client";
import type { Evidence, PracticeSession, Review } from "../api/types";
import { positionsFromPgn } from "../game/chessHelpers";
import { MoveList } from "./MoveList";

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
        ? [[active.actual_uci.slice(0, 2), active.actual_uci.slice(2, 4), "rgb(220, 38, 38)"],
        [active.candidate_uci.slice(0, 2), active.candidate_uci.slice(2, 4), "rgb(22, 163, 74)"]]
        : [];

    function selectFinding(f: Evidence) {
        setActive(f);
        setPly(f.ply);
        setLineStep(0);
    }

    async function practice(f: Evidence) {
        if (review.is_demo) return navigate("/practice");
        try {
            const s = await post<PracticeSession>("/v1/practice/sessions", { evidence_id: f.id });
            navigate(`/practice/${s.session_id}`);
        } catch (e) {
            setError(e instanceof ApiError ? e.message : "Could not start practice.");
        }
    }

    return (
        <section className="review">
            <div className="board-wrap">
                <Chessboard id="review-board" position={fen} arePiecesDraggable={false} customArrows={arrows as never}
                    boardOrientation={review.player_color} />
                <div className="actions">
                    <button onClick={() => { setLineStep(0); setPly(Math.max(0, ply - 1)); }} aria-label="Previous move">◀</button>
                    <button onClick={() => { setLineStep(0); setPly(Math.min(positions.length - 1, ply + 1)); }} aria-label="Next move">▶</button>
                </div>
            </div>
            <aside className="panel">
                <p className="coverage">
                    Analysed {review.positions_analyzed} of {review.positions_total} of your moves
                    {review.engine ? ` with ${review.engine}` : ""} · pipeline {review.pipeline_version}
                    {review.analysis_state === "partial" && " · partial analysis"}
                </p>
                {review.findings.length === 0 && review.analysis_state === "succeeded" && (
                    <p>No missed knight forks were detected in this game at our analysis budget.</p>
                )}
                <ol className="findings">
                    {review.findings.map((f) => (
                        <li key={f.id} className={f === active ? "active" : ""}>
                            <button className="link" onClick={() => selectFinding(f)}>
                                Move {Math.floor(f.ply / 2) + 1}: missed {f.candidate_san}
                            </button>
                            {f === active && (
                                <div>
                                    <p>{f.explanation}</p>
                                    <p className="line">
                                        Line: {f.line_san.map((san, i) => (
                                            <button key={i} className={`move ${lineStep === i + 1 ? "current" : ""}`}
                                                onClick={() => setLineStep(i + 1)}>{san}</button>
                                        ))}
                                    </p>
                                    <button className="primary" onClick={() => practice(f)}>Practice this idea</button>
                                </div>
                            )}
                        </li>
                    ))}
                </ol>
                {error && <p className="error" role="alert">{error}</p>}
                <MoveList sans={sans} current={ply - 1} onSelect={(p) => { setLineStep(0); setPly(p + 1); }}
                    highlight={review.findings.map((f) => f.ply)} />
            </aside>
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
import type { Square } from "chess.js";
import { Chess } from "chess.js";
import { useEffect, useState } from "react";
import { Chessboard } from "react-chessboard";
import { useNavigate, useParams } from "react-router-dom";
import { ApiError, api, post } from "../api/client";
import type { MoveResult, PracticeSession } from "../api/types";
import { PromotionDialog } from "../components/PromotionDialog";
import { isPromotion } from "../game/chessHelpers";

export function PracticePage() {
  const { sessionId } = useParams();
  // A new key gives a fresh component (fresh state) for every exercise.
  return <PracticeSessionView key={sessionId ?? "new"} sessionId={sessionId} />;
}

function PracticeSessionView({ sessionId }: { sessionId?: string }) {
  const navigate = useNavigate();
  const [session, setSession] = useState<PracticeSession | null>(null);
  const [fen, setFen] = useState<string | null>(null);
  const [message, setMessage] = useState<string>("Find the best move.");
  const [hints, setHints] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [finished, setFinished] = useState(false);
  const [promo, setPromo] = useState<{ from: Square; to: Square } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = sessionId
      ? api<PracticeSession>(`/v1/practice/sessions/${sessionId}`)
      : post<PracticeSession>("/v1/practice/sessions", { concept: "knight_fork" });
    load.then((s) => {
      if (!sessionId) navigate(`/practice/${s.session_id}`, { replace: true });
      setSession(s);
      setFen(s.fen);
      setFinished(s.state !== "active");
      setMessage(s.concept ? "Find the knight fork." : "Find the best move.");
    }).catch((e) => setError(e instanceof ApiError ? e.message : "Could not load an exercise."));
  }, [sessionId, navigate]);

  async function submit(from: Square, to: Square, promotion?: string) {
    if (!session || busy || finished) return false;
    setBusy(true);
    try {
      const r = await post<MoveResult>(`/v1/practice/sessions/${session.session_id}/moves`, { uci: from + to + (promotion ?? "") });
      setFen(r.fen);
      if (r.outcome === "incorrect") setMessage("Not quite. Try again, or take a hint.");
      if (r.outcome === "correct") setMessage("Good! Your opponent replied. Keep going.");
      if (r.outcome === "solved") {
        setFinished(true);
        setMessage(r.first_try_success ? "Solved on the first try!" : "Solved. (Counts as assisted because of hints or retries.)");
      }
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
    return true;
  }

  function onDrop(from: Square, to: Square) {
    if (!fen) return false;
    if (isPromotion(new Chess(fen), from, to)) {
      setPromo({ from, to });
      return false;
    }
    void submit(from, to);
    return true;
  }

  async function hint() {
    if (!session) return;
    const h = await post<{ level: number; text: string }>(`/v1/practice/sessions/${session.session_id}/hint`);
    setHints((prev) => (prev.includes(h.text) ? prev : [...prev, h.text]));
  }

  async function giveUp() {
    if (!session) return;
    const r = await post<MoveResult>(`/v1/practice/sessions/${session.session_id}/give-up`);
    setFen(r.fen);
    setFinished(true);
    setMessage("Here is the final position of the solution.");
  }

  if (error) return <p className="error" role="alert">{error}</p>;
  if (!session || !fen) return <p>Choosing an exercise…</p>;
  return (
    <section className="practice">
      <div className="board-wrap">
        <Chessboard id="practice-board" position={fen} boardOrientation={session.solver_color}
          onPieceDrop={(f, t) => onDrop(f as Square, t as Square)} onPromotionCheck={() => false}
          arePiecesDraggable={!busy && !finished} />
      </div>
      <aside className="panel">
        <h1>{session.mode === "assessment" ? "Assessment" : "Practice"}</h1>
        <p className="status" aria-live="polite">{message}</p>
        <p className="muted">
          You play {session.solver_color}. Exercise rating {session.puzzle_rating} · predicted chance {Math.round(session.predicted_p * 100)}%
        </p>
        {hints.length > 0 && <ul className="hints">{hints.map((h) => <li key={h}>{h}</li>)}</ul>}
        <div className="actions">
          {!finished && <button onClick={hint} disabled={hints.length >= 3}>Hint</button>}
          {!finished && <button onClick={giveUp}>Show solution</button>}
          {finished && <button className="primary" onClick={() => navigate("/practice")}>Next exercise</button>}
        </div>
      </aside>
      {promo && (
        <PromotionDialog color={session.solver_color === "white" ? "w" : "b"} onCancel={() => setPromo(null)}
          onPick={(p) => { void submit(promo.from, promo.to, p); setPromo(null); }} />
      )}
    </section>
  );
}
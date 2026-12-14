import type { Square } from "chess.js";
import { Chess } from "chess.js";
import { ArrowRight, Eye, EyeOff, Lightbulb } from "lucide-react";
import { useEffect, useState } from "react";
import { Chessboard } from "react-chessboard";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError, api, post } from "../api/client";
import type { MoveResult, PracticeConcept, PracticeSession } from "../api/types";
import { boardTheme } from "../components/board";
import { MoveInput } from "../components/MoveInput";
import { PromotionDialog } from "../components/PromotionDialog";
import { Button } from "../components/ui/Button";
import { Panel } from "../components/ui/Card";
import { Badge, ErrorState, Loading, Stat } from "../components/ui/Feedback";
import { isPromotion, parseUci } from "../game/chessHelpers";

export const BLIND_TEST_LENGTH = 5;

export function PracticePage() {
  const { sessionId } = useParams();
  // A new key gives a fresh component (fresh state) for every exercise.
  return <PracticeSessionView key={sessionId ?? "new"} sessionId={sessionId} />;
}

function PracticeSessionView({ sessionId }: { sessionId?: string }) {
  const navigate = useNavigate();
  // Blind test: /practice?mode=assessment&test=1 ... test=5. The theme stays hidden and there are no hints.
  const [params] = useSearchParams();
  const blind = params.get("mode") === "assessment";
  const testNo = Number(params.get("test") ?? "1") || 1;
  const requestedConcept = params.get("concept");
  const search = blind ? `?mode=assessment&test=${testNo}` : requestedConcept ? `?concept=${encodeURIComponent(requestedConcept)}` : "";
  const [session, setSession] = useState<PracticeSession | null>(null);
  const [concepts, setConcepts] = useState<PracticeConcept[] | null>(null);
  const [selectedConcept, setSelectedConcept] = useState("");
  const [fen, setFen] = useState<string | null>(null);
  const [message, setMessage] = useState<string>("Find the best move.");
  const [hints, setHints] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [finished, setFinished] = useState(false);
  const [promo, setPromo] = useState<{ from: Square; to: Square } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const available = await api<PracticeConcept[]>("/v1/practice/concepts");
        if (cancelled) return;
        setConcepts(available);
        const requested = available.find((c) => c.concept === requestedConcept);
        if (!sessionId && !blind) {
          setSelectedConcept(requested?.concept ?? available[0]?.concept ?? "");
          return;
        }
        const s = sessionId
          ? await api<PracticeSession>(`/v1/practice/sessions/${sessionId}`)
          : await post<PracticeSession>("/v1/practice/sessions", blind ? { mode: "assessment" } : { concept: requested!.concept });
        if (cancelled) return;
        if (!sessionId) navigate(`/practice/${s.session_id}${search}`, { replace: true });
        setSession(s);
        setFen(s.fen);
        setFinished(s.state !== "active");
        setMessage(s.concept ? available.find((c) => c.concept === s.concept)?.prompt ?? "Find the best move." : "Find the best move.");
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not load an exercise.");
      }
    }
    void load();
    return () => { cancelled = true; };
  }, [sessionId, navigate, blind, search, requestedConcept]);

  async function startSelectedConcept() {
    if (!selectedConcept || busy) return;
    setBusy(true);
    try {
      const s = await post<PracticeSession>("/v1/practice/sessions", { concept: selectedConcept });
      // The new URL gives this page a new key, so a fresh view loads the session. Showing it here as well made the
      // exercise appear twice, and a move typed in between was lost (found by the P15.11 typed-move test).
      navigate(`/practice/${s.session_id}?concept=${encodeURIComponent(selectedConcept)}`, { replace: true });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load an exercise.");
      setBusy(false);
    }
  }

  async function submit(from: Square, to: Square, promotion?: string) {
    if (!session || busy || finished) return false;
    setBusy(true);
    try {
      const r = await post<MoveResult>(`/v1/practice/sessions/${session.session_id}/moves`, { uci: from + to + (promotion ?? "") });
      setFen(r.fen);
      if (r.outcome === "incorrect") setMessage("Not quite. Try again, or take a hint.");
      if (r.outcome === "correct") {
        const reply = replySan(fen, from + to + (promotion ?? ""), r.opponent_reply_uci);
        setMessage(`Good! Your opponent replied${reply ? ` ${reply}` : ""}. Keep going.`);
      }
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

  if (error) return <ErrorState message={error} />;
  if (!session || !fen) {
    if (!concepts || blind) return <Loading>Choosing an exercise…</Loading>;
    return (
      <section className="mx-auto w-full max-w-xl">
        <h1 className="sr-only">Practice</h1>
        <Panel title="Choose what to practice">
          <label className="flex flex-col gap-2 text-sm font-medium" htmlFor="practice-concept">Concept
            <select id="practice-concept" className="rounded-lg border border-line bg-panel px-3 py-2 text-ink"
              value={selectedConcept} onChange={(event) => setSelectedConcept(event.target.value)}>
              {concepts.map((concept) => <option key={concept.concept} value={concept.concept}>{concept.label}</option>)}
            </select>
          </label>
          <Button className="mt-4" onClick={startSelectedConcept} disabled={!selectedConcept || busy}>Start practicing</Button>
        </Panel>
      </section>
    );
  }
  const isTest = session.mode === "assessment"; // the server's word, not just the URL
  return (
    <section className="grid gap-6 lg:grid-cols-[minmax(0,600px)_minmax(0,1fr)]">
      <div className="w-full max-w-[600px]">
        <Chessboard id="practice-board" position={fen} boardOrientation={session.solver_color}
          onPieceDrop={(f, t) => onDrop(f as Square, t as Square)} onPromotionCheck={() => false}
          arePiecesDraggable={!busy && !finished} {...boardTheme} />
        <MoveInput getChess={() => new Chess(fen)}
          blocked={finished ? "This exercise is finished." : busy ? "Checking your move…" : null}
          onMove={(from, to, promotion) => { if (promotion) void submit(from, to, promotion); else onDrop(from, to); }} />
      </div>
      <div className="flex flex-col gap-4">
        <Panel title={isTest ? "Blind test" : "Exercise"}
          actions={isTest ? <Badge tone="accent"><EyeOff aria-hidden="true" className="size-3" />theme hidden</Badge>
            : session.concept && <Badge tone="brand">{session.concept.replace("_", " ")}</Badge>}>
          <h1 className="font-serif text-2xl font-medium">{isTest ? `Blind test: puzzle ${testNo} of ${BLIND_TEST_LENGTH}` : "Practice"}</h1>
          <p className="mt-2 text-lg" aria-live="polite">{message}</p>
          <p className="mt-1 text-sm text-muted">You play {session.solver_color}.</p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            <Stat label="Exercise rating" value={session.puzzle_rating} />
            <Stat label="Predicted chance" value={`${Math.round(session.predicted_p * 100)}%`} />
          </div>
          {isTest && <p className="mt-4 text-sm text-muted">The theme is hidden and there are no hints, so this measures what you spot on your own.</p>}
          {hints.length > 0 && (
            <ul className="mt-4 flex flex-col gap-2">
              {hints.map((h) => (
                <li key={h} className="flex items-start gap-2 rounded-lg border border-accent-700/50 bg-accent-500/10 px-3 py-2 text-sm text-accent-300">
                  <Lightbulb aria-hidden="true" className="mt-0.5 size-4 shrink-0" />{h}
                </li>
              ))}
            </ul>
          )}
          <div className="mt-5 flex flex-wrap gap-2">
            {!finished && !isTest && <Button variant="secondary" onClick={hint} disabled={hints.length >= 3}><Lightbulb aria-hidden="true" className="size-4" />Hint</Button>}
            {!finished && <Button variant="ghost" onClick={giveUp}><Eye aria-hidden="true" className="size-4" />Show solution</Button>}
            {finished && !isTest && <Button onClick={() => navigate("/practice")}>Next exercise<ArrowRight aria-hidden="true" className="size-4" /></Button>}
            {finished && isTest && testNo < BLIND_TEST_LENGTH && (
              <Button onClick={() => navigate(`/practice?mode=assessment&test=${testNo + 1}`)}>Next test puzzle<ArrowRight aria-hidden="true" className="size-4" /></Button>
            )}
            {finished && isTest && testNo >= BLIND_TEST_LENGTH && (
              <Button onClick={() => navigate("/progress")}>See your results<ArrowRight aria-hidden="true" className="size-4" /></Button>
            )}
          </div>
        </Panel>
      </div>
      {promo && (
        <PromotionDialog color={session.solver_color === "white" ? "w" : "b"} onCancel={() => setPromo(null)}
          onPick={(p) => { void submit(promo.from, promo.to, p); setPromo(null); }} />
      )}
    </section>
  );
}

/** The opponent's reply in SAN (for the announcement), or "" if it cannot be worked out. */
function replySan(fenBefore: string | null, ourUci: string, replyUci: string | null): string {
  if (!fenBefore || !replyUci) return "";
  try {
    const chess = new Chess(fenBefore);
    chess.move(parseUci(ourUci));
    return chess.move(parseUci(replyUci)).san;
  } catch {
    return "";
  }
}

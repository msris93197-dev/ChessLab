import type { Square } from "chess.js";
import { Cpu, Download, Flag, History, RotateCcw, ScanSearch, Settings2, Swords } from "lucide-react";
import { type CSSProperties, useEffect, useMemo, useState } from "react";
import { Chessboard } from "react-chessboard";
import { ApiError, post } from "../api/client";
import type { GameCreated } from "../api/types";
import { boardTheme, LAST_MOVE_FROM, LAST_MOVE_TO, SELECTED } from "../components/board";
import { PageHeader } from "../components/layout/PageHeader";
import { MoveInput } from "../components/MoveInput";
import { MoveList } from "../components/MoveList";
import { PromotionDialog } from "../components/PromotionDialog";
import { Button, ButtonLink } from "../components/ui/Button";
import { Card, Panel } from "../components/ui/Card";
import { Alert, Badge } from "../components/ui/Feedback";
import { Select } from "../components/ui/Select";
import { STRENGTHS } from "../engine/stockfish";
import { buildPgn, isPromotion } from "../game/chessHelpers";
import { clearSavedGame, loadSavedGame, saveGame } from "../game/savedGame";
import { useChessGame, type Opponent, type Side } from "../game/useChessGame";
import { cn } from "../lib/cn";

const OPPONENT_IDS = [...STRENGTHS.map((s) => s.id), "legacy"];

function opponentLabel(id: string): string {
  return id === "legacy" ? "My original engine" : `Stockfish: ${STRENGTHS.find((s) => s.id === id)?.label ?? id}`;
}

export function PlayPage() {
  const [side, setSide] = useState<Side>("w");
  const [opponentId, setOpponentId] = useState("casual");
  const [started, setStarted] = useState(false);
  const [resumable, setResumable] = useState(() => loadSavedGame(OPPONENT_IDS)); // P15.10: an unfinished game
  const [resumeMoves, setResumeMoves] = useState<string[]>([]);
  const [gameNo, setGameNo] = useState(0); // a fresh Game (and engine state) for every start

  function begin(moves: string[]) {
    setResumeMoves(moves);
    setGameNo((n) => n + 1);
    setStarted(true);
  }

  if (!started) {
    return (
      <section>
        <PageHeader eyebrow="Play" title="Play against the engine"
          description="Stockfish runs in your browser at the strength you choose. Finish or resign, then send the game to review." />
        {resumable && (
          <Card className="mb-6 max-w-xl p-6">
            <h2 className="font-medium">You have an unfinished game</h2>
            <p className="mt-1 text-sm text-muted">
              {resumable.moves.length} moves, you played {resumable.side === "w" ? "White" : "Black"} against {opponentLabel(resumable.opponentId)}.
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button onClick={() => { setSide(resumable.side); setOpponentId(resumable.opponentId); begin(resumable.moves); }}>
                <History aria-hidden="true" className="size-4" />Resume game
              </Button>
              <Button variant="secondary" onClick={() => { clearSavedGame(); setResumable(null); }}>New game</Button>
            </div>
          </Card>
        )}
        <Card className="max-w-xl p-6">
          <fieldset>
            <legend className="text-sm font-medium">Your side</legend>
            <div className="mt-2 grid grid-cols-2 gap-3">
              {(["w", "b"] as const).map((s) => (
                <label key={s} className={cn(
                  "flex cursor-pointer items-center gap-3 rounded-lg border px-4 py-3 text-sm transition-colors",
                  side === s ? "border-brand-500 bg-brand-50 text-ink" : "border-line bg-panel text-muted hover:text-ink")}>
                  <input type="radio" name="side" className="accent-brand-500" checked={side === s} onChange={() => setSide(s)} />
                  <span aria-hidden="true" className={cn("size-4 rounded-sm border border-line", s === "w" ? "bg-board-light" : "bg-surface")} />
                  {s === "w" ? "White" : "Black"}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="mt-5">
            <Select label="Opponent" value={opponentId} onChange={(e) => setOpponentId(e.target.value)}>
              {STRENGTHS.map((s) => <option key={s.id} value={s.id}>Stockfish: {s.label}</option>)}
              <option value="legacy">My original engine (minimax, depth 3)</option>
            </Select>
          </div>
          <Button size="lg" className="mt-6 w-full" onClick={() => { clearSavedGame(); setResumable(null); begin([]); }}>
            <Swords aria-hidden="true" className="size-5" />Start game
          </Button>
        </Card>
      </section>
    );
  }
  const opponent: Opponent = opponentId === "legacy"
    ? { kind: "legacy" }
    : { kind: "stockfish", strength: STRENGTHS.find((s) => s.id === opponentId)! };
  return (
    <Game key={gameNo} side={side} opponent={opponent} opponentId={opponentId} resumeMoves={resumeMoves}
      onNewGame={() => { clearSavedGame(); setResumable(null); setStarted(false); }} />
  );
}

type GameProps = { side: Side; opponent: Opponent; opponentId: string; resumeMoves: string[]; onNewGame: () => void };

function Game({ side, opponent, opponentId, resumeMoves, onNewGame }: GameProps) {
  const game = useChessGame(side, opponent, resumeMoves);
  const [selected, setSelected] = useState<Square | null>(null);
  const [pendingPromotion, setPendingPromotion] = useState<{ from: Square; to: Square } | null>(null);
  const [saved, setSaved] = useState<GameCreated | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [today] = useState(() => new Date().toISOString().slice(0, 10).replace(/-/g, "."));
  const engineLabel = opponent.kind === "legacy" ? "original-minimax-d3" : `stockfish-wasm-${opponent.strength.id}`;
  const opponentName = opponent.kind === "legacy" ? "Original minimax engine" : `Stockfish · ${opponent.strength.label}`;

  // P15.10: keep an unfinished game across a refresh. Saved after every move; cleared when the game ends
  // (checkmate, draw, resignation; a game is sent for review only after it ends) or is restarted.
  useEffect(() => {
    if (game.status.over || game.sans.length === 0) clearSavedGame();
    else saveGame({ moves: game.sans, side, opponentId });
  }, [game.sans, game.status.over, side, opponentId]);

  const pgn = useMemo(() => buildPgn(game.sans, {
    Event: "ChessLab game", Site: window.location.host, Date: today,
    White: side === "w" ? "You" : engineLabel, Black: side === "b" ? "You" : engineLabel, Result: game.status.result,
  }), [game.sans, game.status.result, side, engineLabel, today]);

  function tryMove(from: Square, to: Square): boolean {
    if (isPromotion(game.getChess(), from, to)) {
      setPendingPromotion({ from, to });
      return false; // wait for the dialog
    }
    const ok = game.playMove(from, to);
    setSelected(null);
    return ok;
  }

  function onSquareClick(square: Square) {
    // Click-to-move: first click selects your piece, second click moves it (works on touch screens too).
    const piece = game.getChess().get(square);
    if (selected && selected !== square && !(piece && piece.color === side)) {
      tryMove(selected, square);
      return;
    }
    setSelected(piece && piece.color === side ? square : null);
  }

  async function saveForReview() {
    setSaving(true);
    setSaveError(null);
    try {
      setSaved(await post<GameCreated>("/v1/games", {
        pgn, player_color: side === "w" ? "white" : "black", engine_label: engineLabel,
      }));
    } catch (e) {
      setSaveError(e instanceof ApiError ? e.message : "Could not save the game.");
    } finally {
      setSaving(false);
    }
  }

  function downloadPgn() {
    const url = URL.createObjectURL(new Blob([pgn], { type: "application/x-chess-pgn" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "chesslab-game.pgn";
    a.click();
    URL.revokeObjectURL(url);
  }

  // P15.11: screen readers hear the engine's reply ("Stockfish · Casual played Nc6"). With White, the engine
  // makes the even-numbered moves; with Black, the odd-numbered ones.
  const lastSan = game.sans.at(-1);
  const engineMovedLast = game.sans.length > 0 && (game.sans.length % 2 === 1) === (side === "b");
  const engineReply = engineMovedLast && lastSan ? `${opponentName} played ${lastSan}` : "";

  const highlight: Record<string, CSSProperties> = {};
  if (game.lastMove) {
    highlight[game.lastMove.from] = LAST_MOVE_FROM;
    highlight[game.lastMove.to] = LAST_MOVE_TO;
  }
  if (selected) highlight[selected] = SELECTED;

  return (
    <section className="grid gap-6 lg:grid-cols-[minmax(0,600px)_minmax(0,1fr)]">
      <h1 className="sr-only">Game against {opponentName}</h1>
      <div className="w-full max-w-[600px]">
        <div className="mb-3 flex items-center justify-between text-sm">
          <span className="flex items-center gap-2 text-muted"><Cpu aria-hidden="true" className="size-4" />{opponentName}</span>
          <Badge tone={game.thinking ? "accent" : "neutral"}>{game.thinking ? "thinking" : "ready"}</Badge>
        </div>
        <Chessboard
          id="play-board"
          position={game.fen}
          boardOrientation={side === "w" ? "white" : "black"}
          onPieceDrop={(from, to) => tryMove(from as Square, to as Square)}
          onSquareClick={(sq) => onSquareClick(sq as Square)}
          onPromotionCheck={() => false}
          customSquareStyles={highlight}
          arePiecesDraggable={!game.thinking && !game.status.over}
          {...boardTheme}
        />
        <MoveInput getChess={game.getChess}
          blocked={game.status.over ? "The game is over." : game.thinking ? "Wait for the engine's move." : null}
          onMove={(from, to, promotion) => { if (promotion) game.playMove(from, to, promotion); else tryMove(from, to); }} />
        <p className="sr-only" aria-live="polite">{engineReply}</p>
      </div>
      <div className="flex flex-col gap-4">
        <Panel title="Game">
          <p className="text-lg font-medium" aria-live="polite">
            {game.thinking ? "Engine is thinking…" : game.status.text}
          </p>
          {game.engineError && (
            <Alert className="mt-3">
              {game.engineError} <Button size="sm" variant="secondary" className="ml-2" onClick={game.retryEngine}>Retry engine</Button>
            </Alert>
          )}
          <div className="mt-4 flex flex-wrap gap-2">
            {!game.status.over && <Button variant="secondary" size="sm" onClick={game.resign}><Flag aria-hidden="true" className="size-4" />Resign</Button>}
            <Button variant="secondary" size="sm" onClick={game.restart}><RotateCcw aria-hidden="true" className="size-4" />Restart</Button>
            <Button variant="ghost" size="sm" onClick={onNewGame}><Settings2 aria-hidden="true" className="size-4" />New setup</Button>
            <Button variant="ghost" size="sm" onClick={downloadPgn} disabled={game.sans.length === 0}><Download aria-hidden="true" className="size-4" />Export PGN</Button>
          </div>
          {game.status.over && game.sans.length > 0 && (
            <div className="mt-5 border-t border-line pt-4">
              {!saved && (
                <Button onClick={saveForReview} loading={saving}>
                  <ScanSearch aria-hidden="true" className="size-4" />{saving ? "Saving…" : "Review game"}
                </Button>
              )}
              {saveError && <Alert className="mt-3">{saveError} <Button size="sm" variant="secondary" className="ml-2" onClick={saveForReview}>Try again</Button></Alert>}
              {saved && <ButtonLink to={`/review/${saved.game_id}`}>Open review →</ButtonLink>}
            </div>
          )}
        </Panel>
        <Panel title="Moves">
          <MoveList sans={game.sans} current={game.sans.length - 1} />
        </Panel>
      </div>
      {pendingPromotion && (
        <PromotionDialog
          color={side}
          onCancel={() => setPendingPromotion(null)}
          onPick={(piece) => {
            game.playMove(pendingPromotion.from, pendingPromotion.to, piece);
            setPendingPromotion(null);
            setSelected(null);
          }}
        />
      )}
    </section>
  );
}

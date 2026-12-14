import { Chess, type Square } from "chess.js";
import { useCallback, useEffect, useRef, useState } from "react";
import { legacyBestMove } from "../engine/legacy";
import { StockfishEngine, type Strength } from "../engine/stockfish";
import { START_FEN, parseUci, statusOf, uciOf, type Ending, type Status } from "./chessHelpers";

export type Side = "w" | "b";
export type Opponent = { kind: "stockfish"; strength: Strength } | { kind: "legacy" };

type View = { fen: string; sans: string[]; lastMove: { from: Square; to: Square } | null; status: Status };

function viewOf(chess: Chess, ending: Ending = null): View {
  const history = chess.history({ verbose: true });
  const last = history.at(-1);
  return {
    fen: chess.fen(),
    sans: history.map((m) => m.san),
    lastMove: last ? { from: last.from, to: last.to } : null,
    status: statusOf(chess, ending),
  };
}

/** All game state in one hook. The browser plays the whole game; the server re-checks it afterwards.
 *  The mutable chess.js object lives in a ref (only touched in handlers/effects);
 *  everything the UI renders lives in React state (`view`). */
export function useChessGame(playerSide: Side, opponent: Opponent, resumeMoves: readonly string[] = []) {
  // A resumed game (P15.10) starts from its saved moves, so the very first render shows the restored position.
  const [initial] = useState(() => {
    const chess = new Chess();
    for (const san of resumeMoves) chess.move(san);
    return chess;
  });
  const chessRef = useRef(initial);
  const engineRef = useRef<StockfishEngine | null>(null);
  const gameIdRef = useRef(0); // increments when the game ends off the board, so a late engine reply is ignored
  const [view, setView] = useState<View>(() => viewOf(initial));
  const [thinking, setThinking] = useState(false);
  const [engineError, setEngineError] = useState<string | null>(null);

  useEffect(() => {
    if (opponent.kind === "stockfish") engineRef.current = new StockfishEngine();
    return () => {
      engineRef.current?.terminate();
      engineRef.current = null;
    };
  }, [opponent.kind]);

  const engineToMove = !view.status.over && (view.fen.split(" ")[1] as Side) !== playerSide;

  // Whenever it becomes the engine's turn, ask it for a move (this also covers "player chose Black").
  useEffect(() => {
    if (!engineToMove || engineError) return;
    const myGame = gameIdRef.current;
    const chess = chessRef.current;
    let active = true;
    const think = async () => {
      setThinking(true);
      try {
        const history = chess.history({ verbose: true }).map(uciOf);
        const uci = opponent.kind === "legacy"
          ? await legacyBestMove(chess.fen())
          : await engineRef.current!.bestMove(START_FEN, history, opponent.strength);
        if (!active || myGame !== gameIdRef.current) return; // resigned or flagged meanwhile
        chess.move(parseUci(uci));
        setView(viewOf(chess));
      } catch (e) {
        if (active && myGame === gameIdRef.current) setEngineError(e instanceof Error ? e.message : String(e));
      } finally {
        if (active) setThinking(false);
      }
    };
    void think();
    return () => {
      active = false;
    };
  }, [engineToMove, engineError, view.fen, opponent]);

  /** Returns true if the move was legal and played. */
  const playMove = useCallback((from: Square, to: Square, promotion?: string): boolean => {
    const chess = chessRef.current;
    if (thinking || view.status.over || chess.turn() !== playerSide) return false;
    try {
      chess.move({ from, to, promotion });
    } catch {
      return false; // chess.js v1 throws on illegal moves
    }
    setView(viewOf(chess));
    return true;
  }, [thinking, view.status.over, playerSide]);

  const resign = useCallback(() => {
    gameIdRef.current += 1; // drop any in-flight engine reply
    setThinking(false);
    setView(viewOf(chessRef.current, { by: "resign", side: playerSide }));
  }, [playerSide]);

  /** P15.12: the player's clock reached zero. */
  const loseOnTime = useCallback(() => {
    if (view.status.over) return;
    gameIdRef.current += 1;
    setThinking(false);
    setView(viewOf(chessRef.current, { by: "time", side: playerSide }));
  }, [playerSide, view.status.over]);

  // P15.12: take back the last full move (the engine's reply and your move before it). Only on your turn,
  // so the engine is never thinking about a position that is about to disappear. With Black, the engine's
  // first move stays: there is no move of yours before it.
  const canTakeBack = !view.status.over && !thinking && (view.fen.split(" ")[1] as Side) === playerSide
    && view.sans.length >= (playerSide === "w" ? 2 : 3);
  const takeBack = useCallback(() => {
    if (!canTakeBack) return;
    const chess = chessRef.current;
    chess.undo();
    chess.undo();
    setEngineError(null);
    setView(viewOf(chess));
  }, [canTakeBack]);

  /** For event handlers only (e.g. "is this a promotion?"). Never call during render. */
  const getChess = useCallback(() => chessRef.current, []);

  return { ...view, thinking, engineError, playMove, resign, loseOnTime, canTakeBack, takeBack, getChess,
    retryEngine: () => setEngineError(null) };
}

// Talks UCI to Stockfish compiled to WebAssembly, running in a Web Worker so the page never freezes.
// The exact .js file copied into public/stockfish/ in P4.07 (served by Vite from public/ at this URL).
export const STOCKFISH_URL = "/stockfish/stockfish-19-lite-single.js";

export type Strength = { id: string; label: string; skill: number; movetimeMs: number };

// Descriptive labels only. We have not measured Elo for these settings, so we do not claim any.
export const STRENGTHS: Strength[] = [
  { id: "beginner", label: "Beginner", skill: 0, movetimeMs: 100 },
  { id: "casual", label: "Casual", skill: 5, movetimeMs: 200 },
  { id: "club", label: "Club", skill: 10, movetimeMs: 400 },
  { id: "strong", label: "Strong", skill: 15, movetimeMs: 800 },
  { id: "max", label: "Maximum", skill: 20, movetimeMs: 1500 },
];

type Listener = (line: string) => void;

/** A UCI score from the side to move's point of view. */
export type SideScore = { cp: number; mate: null } | { cp: null; mate: number };

/** Reads the score from a UCI "info" line. Ignores bound-only scores and lines of other PVs than the first. */
export function parseInfoScore(line: string): SideScore | null {
  if (!line.startsWith("info ") || / (lowerbound|upperbound)\b/.test(line)) return null;
  const pv = line.match(/ multipv (\d+)/);
  if (pv && pv[1] !== "1") return null;
  const m = line.match(/ score (cp|mate) (-?\d+)/);
  if (!m) return null;
  const value = Number(m[2]);
  return m[1] === "cp" ? { cp: value, mate: null } : { cp: null, mate: value };
}

export class StockfishEngine {
  private worker: Worker;
  private listeners = new Set<Listener>();
  private ready: Promise<void>;
  private timers = new Set<ReturnType<typeof setTimeout>>();

  constructor(url = STOCKFISH_URL) {
    this.worker = new Worker(url);
    this.worker.onmessage = (e: MessageEvent) => {
      const line = typeof e.data === "string" ? e.data : String(e.data);
      this.listeners.forEach((l) => l(line));
    };
    this.ready = this.waitFor("uciok", () => this.send("uci")).then(() => this.isReady());
  }

  private send(command: string) {
    this.worker.postMessage(command);
  }

  // Sends a command and resolves with the first output line that starts with `prefix`.
  private waitFor(prefix: string, start: () => void, timeoutMs = 15000): Promise<string> {
    return new Promise((resolve, reject) => {
      const onLine = (line: string) => {
        if (line.startsWith(prefix)) {
          clearTimeout(timer);
          this.timers.delete(timer);
          this.listeners.delete(onLine);
          resolve(line);
        }
      };
      const timer = setTimeout(() => {
        this.timers.delete(timer);
        this.listeners.delete(onLine);
        reject(new Error(`Engine did not answer "${prefix}" in time`));
      }, timeoutMs);
      this.timers.add(timer);
      this.listeners.add(onLine);
      start();
    });
  }

  private async isReady() {
    await this.waitFor("readyok", () => this.send("isready"));
  }

  async newGame() {
    await this.ready;
    this.send("ucinewgame");
    await this.isReady();
  }

  /** Returns a UCI move such as "e2e4" or "e7e8q". Sends the whole move list so repetitions are known. */
  async bestMove(startFen: string, movesUci: string[], strength: Strength): Promise<string> {
    await this.ready;
    this.send(`setoption name Skill Level value ${strength.skill}`);
    const moves = movesUci.length ? ` moves ${movesUci.join(" ")}` : "";
    this.send(`position fen ${startFen}${moves}`);
    const line = await this.waitFor("bestmove", () => this.send(`go movetime ${strength.movetimeMs}`),
      strength.movetimeMs + 15000);
    const move = line.split(" ")[1];
    if (!move || move === "(none)") throw new Error("Engine found no legal move");
    return move;
  }

  /** P16.02: searches one position to a fixed depth and returns the last full-strength score and the best move.
   *  The score is from the side to move's point of view, as UCI reports it. Use a separate engine from play's. */
  async analyse(fen: string, depth: number): Promise<{ score: SideScore; best: string | null }> {
    await this.ready;
    let score: SideScore | null = null;
    const onInfo = (line: string) => {
      const parsed = parseInfoScore(line);
      if (parsed) score = parsed;
    };
    this.listeners.add(onInfo);
    try {
      this.send(`position fen ${fen}`);
      const line = await this.waitFor("bestmove", () => this.send(`go depth ${depth}`), 120000);
      const move = line.split(" ")[1];
      if (!score) throw new Error("Engine returned no score");
      return { score, best: move && move !== "(none)" ? move : null };
    } finally {
      this.listeners.delete(onInfo);
    }
  }

  // P15.12: also cancel pending timeouts. Before, an engine closed while starting up (leaving Play, or React's
  // development double mount) rejected its start-up promise 15 s later with nobody listening.
  terminate() {
    this.timers.forEach(clearTimeout);
    this.timers.clear();
    this.listeners.clear();
    this.worker.terminate();
  }
}

// One place that knows how to talk to the backend: base URL, token (guest or signed-in device), error shape.
import { readAccount, writeAccount } from "./accountStore";

const BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8010";
const TOKEN_KEY = "chesslab.guestToken";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function readToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // private mode or blocked storage: we simply create a new guest
  }
}

function writeToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

export type ServerState = "checking" | "waking" | "ready" | "unreachable";

let wake: Promise<void> | null = null;
const wakeListeners = new Set<(state: ServerState) => void>();
let serverState: ServerState = "checking";

function setServerState(state: ServerState) {
  serverState = state;
  wakeListeners.forEach((l) => l(state));
}

/** P15.14: wake the API as soon as any page loads, so a visitor who plays first never waits on a cold server
 *  later. Render Free sleeps after ~15 idle minutes and then takes up to a minute to answer. /health/live does
 *  not touch the database, so this never wakes Neon by itself. Runs once per page load; keeps trying for 2 minutes. */
export function wakeServer(listener: (state: ServerState) => void): () => void {
  wakeListeners.add(listener);
  listener(serverState);
  wake ??= (async () => {
    const started = Date.now();
    const slow = setTimeout(() => { if (serverState === "checking") setServerState("waking"); }, 1500);
    while (Date.now() - started < 120_000) {
      try {
        const res = await fetch(`${BASE}/health/live`, { signal: AbortSignal.timeout(30_000) });
        if (res.ok) {
          clearTimeout(slow);
          setServerState("ready");
          return;
        }
      } catch { /* asleep (connection held open, then 502/timeout) or offline: try again */ }
      if (serverState === "checking") setServerState("waking");
      await new Promise((r) => setTimeout(r, 3000));
    }
    clearTimeout(slow);
    setServerState("unreachable");
  })();
  return () => { wakeListeners.delete(listener); };
}

let pendingSession: Promise<string> | null = null;

async function ensureToken(): Promise<string> {
  const existing = readToken();
  if (existing) return existing;
  // If three components ask at once, create ONE session, not three.
  pendingSession ??= (async () => {
    let res: Response;
    try {
      res = await fetch(`${BASE}/v1/sessions`, { method: "POST" });
    } catch {
      throw new ApiError(0, "NETWORK", "Cannot reach the server. Check your connection.");
    }
    if (!res.ok) throw new ApiError(res.status, "SESSION_FAILED", "Could not start a guest session.");
    const body = (await res.json()) as { token: string };
    writeToken(body.token);
    return body.token;
  })().finally(() => {
    pendingSession = null;
  });
  return pendingSession;
}

export async function api<T>(path: string, init: RequestInit = {}, retryAuth = true): Promise<T> {
  const token = await ensureToken();
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Cannot reach the server. Check your connection.");
  }
  if (res.status === 401 && retryAuth) {
    writeToken(null); // expired guest: start a fresh one once
    if (readAccount()) writeAccount(null); // an expired sign-in: this browser is a guest again (P15.13)
    return api<T>(path, init, false);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, body?.error?.code ?? `HTTP_${res.status}`, body?.error?.message ?? res.statusText);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export function forgetGuest() {
  writeToken(null);
  writeAccount(null);
}

/** P15.13: after signing in, this browser uses the signed-in device's token instead of the guest token. */
export function adoptSignedInToken(token: string, login: string) {
  writeToken(token);
  writeAccount({ login });
}

/** Public, no token and no database: is GitHub sign-in turned on for this server? */
export async function signInProviders(): Promise<{ github: boolean }> {
  try {
    const res = await fetch(`${BASE}/v1/auth/providers`);
    return res.ok ? ((await res.json()) as { github: boolean }) : { github: false };
  } catch {
    return { github: false };
  }
}
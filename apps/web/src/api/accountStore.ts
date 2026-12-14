// P15.13: which GitHub account this browser is signed in as (only for display; the token is what counts).
const KEY = "chesslab.account";

export type AccountInfo = { login: string };

const listeners = new Set<(a: AccountInfo | null) => void>();

export function readAccount(): AccountInfo | null {
  try {
    const raw = localStorage.getItem(KEY);
    const a = raw ? JSON.parse(raw) : null;
    return typeof a?.login === "string" ? { login: a.login } : null;
  } catch {
    return null;
  }
}

export function writeAccount(account: AccountInfo | null): void {
  try {
    if (account) localStorage.setItem(KEY, JSON.stringify(account));
    else localStorage.removeItem(KEY);
  } catch { /* ignore */ }
  listeners.forEach((l) => l(account));
}

export function onAccountChange(listener: (a: AccountInfo | null) => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

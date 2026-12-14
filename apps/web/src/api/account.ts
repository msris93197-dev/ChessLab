// P15.13: optional GitHub sign-in. Guests never need it.
import { api, forgetGuest, post, adoptSignedInToken } from "./client";

const RETURN_KEY = "chesslab.signInReturnTo";

export type SignedIn = {
  token: string;
  login: string;
  moved: { games: number; imports: number; practice_sessions: number; ratings: number };
};

/** Asks the API for GitHub's sign-in URL (with a fresh state tied to this guest) and goes there. */
export async function startGitHubSignIn(): Promise<void> {
  const { authorize_url } = await post<{ authorize_url: string }>("/v1/auth/github/start");
  try { sessionStorage.setItem(RETURN_KEY, window.location.pathname); } catch { /* ignore */ }
  window.location.assign(authorize_url);
}

/** Called by /auth/callback. Moves this guest's data into the account and switches to the account's token. */
export async function completeGitHubSignIn(code: string, state: string): Promise<SignedIn> {
  const result = await post<SignedIn>("/v1/auth/github/complete", { code, state });
  adoptSignedInToken(result.token, result.login);
  return result;
}

export function takeReturnPath(): string {
  try {
    const path = sessionStorage.getItem(RETURN_KEY);
    sessionStorage.removeItem(RETURN_KEY);
    return path && path.startsWith("/") && !path.startsWith("//") ? path : "/games";
  } catch {
    return "/games";
  }
}

/** Signs out this device only; the account and its data stay. The browser becomes a fresh guest. */
export async function signOut(): Promise<void> {
  await api("/v1/auth/sign-out", { method: "POST" }, false).catch(() => undefined);
  forgetGuest();
}

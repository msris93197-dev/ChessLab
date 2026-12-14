import { CheckCircle2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { completeGitHubSignIn, takeReturnPath, type SignedIn } from "../api/account";
import { ApiError } from "../api/client";
import { PageHeader } from "../components/layout/PageHeader";
import { ButtonLink } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Alert, Loading } from "../components/ui/Feedback";

// GitHub sends the browser back here with ?code=...&state=... (P15.13). Each code works once, so the request is
// made once per code even though React's development mode runs effects twice.
const attempts = new Map<string, Promise<SignedIn>>();

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

export function AuthCallbackPage() {
  const [params] = useSearchParams();
  const code = params.get("code");
  const state = params.get("state");
  const denied = params.get("error");
  const [result, setResult] = useState<SignedIn | null>(null);
  const [error, setError] = useState<string | null>(
    denied ? "Sign-in was cancelled on GitHub. You are still using ChessLab as a guest." :
      !code || !state ? "This page is only used while signing in. Nothing to do here." : null);
  const [returnTo] = useState(takeReturnPath);

  useEffect(() => {
    if (!code || !state || denied) return;
    let attempt = attempts.get(code);
    if (!attempt) {
      attempt = completeGitHubSignIn(code, state);
      attempts.set(code, attempt);
    }
    let active = true;
    attempt.then(
      (r) => { if (active) setResult(r); },
      (e) => { if (active) setError(e instanceof ApiError ? e.message : "Sign-in failed. Please try again."); });
    return () => { active = false; };
  }, [code, state, denied]);

  return (
    <section>
      <PageHeader eyebrow="Account" title="Signing in with GitHub" />
      <Card className="max-w-xl p-6">
        {error && <Alert>{error}</Alert>}
        {!error && !result && <Loading>Finishing sign-in…</Loading>}
        {result && (
          <div role="status">
            <p className="flex items-center gap-2 font-medium"><CheckCircle2 aria-hidden="true" className="size-5 text-brand-500" />
              Signed in as {result.login}.</p>
            <p className="mt-2 text-sm text-muted">
              Moved from this browser into your account: {plural(result.moved.games, "game")},{" "}
              {plural(result.moved.practice_sessions, "practice session")} and {plural(result.moved.ratings, "rating")}.
              Sign in on another device to see them there.
            </p>
          </div>
        )}
        {(result || error) && <div className="mt-5"><ButtonLink to={result ? returnTo : "/"}>Continue</ButtonLink></div>}
      </Card>
    </section>
  );
}

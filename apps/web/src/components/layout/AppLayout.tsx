import { Activity, BookOpen, FlaskConical, Library, LogIn, LogOut, Swords, Target, Trash2, Upload, UserRound, WifiOff } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { signOut, startGitHubSignIn } from "../../api/account";
import { onAccountChange, readAccount, type AccountInfo } from "../../api/accountStore";
import { api, ApiError, forgetGuest, signInProviders, wakeServer, type ServerState } from "../../api/client";
import { cn } from "../../lib/cn";
import { Button } from "../ui/Button";
import { BrandMark } from "./BrandMark";
import { clearSavedGame } from "../../game/savedGame";

const NAV = [
  { to: "/play", label: "Play", icon: Swords },
  { to: "/import", label: "Import", icon: Upload },
  { to: "/games", label: "My games", icon: Library },
  { to: "/practice", label: "Practice", icon: Target },
  { to: "/progress", label: "Progress", icon: Activity },
  { to: "/demo", label: "Demo", icon: FlaskConical },
  { to: "/methodology", label: "Methodology", icon: BookOpen },
] as const;

export function Container({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn("mx-auto w-full max-w-7xl px-4 sm:px-6", className)}>{children}</div>;
}

const SERVER_LABEL: Record<ServerState, string> = {
  checking: "Checking server",
  waking: "Server waking up",
  ready: "Server ready",
  unreachable: "Server unreachable",
};

/** P15.14: pings the API on page load and shows whether it is awake. Play never needs the server. */
function ServerStatus() {
  const [state, setState] = useState<ServerState>("checking");
  useEffect(() => wakeServer(setState), []);
  return (
    <p role="status" data-testid="server-status" data-state={state}
      title={state === "waking" ? "The server runs on a free plan and sleeps when idle; waking up takes up to a minute. Play works meanwhile." : undefined}
      className={cn("ml-auto flex shrink-0 items-center gap-2 rounded-full border px-2 py-2 text-xs font-medium sm:px-3 sm:py-1",
        state === "ready" && "border-brand-500/40 text-ink",
        state === "waking" && "border-accent-500/50 text-ink",
        state === "unreachable" && "border-danger/40 text-danger",
        state === "checking" && "border-line text-muted")}>
      <span aria-hidden="true" className={cn("size-2 rounded-full",
        state === "ready" && "bg-brand-500",
        state === "waking" && "animate-pulse bg-accent-500",
        state === "unreachable" && "bg-danger",
        state === "checking" && "bg-line")} />
      <span className="sr-only sm:not-sr-only">{SERVER_LABEL[state]}</span>
    </p>
  );
}

function useAccount(): AccountInfo | null {
  const [account, setAccount] = useState(readAccount);
  useEffect(() => onAccountChange(setAccount), []);
  return account;
}

/** P15.13: optional GitHub sign-in. Shown only when the server has it configured; guests never need it. */
function AccountControl() {
  const account = useAccount();
  const [available, setAvailable] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    // Ask once the server is awake, so a cold start costs one waiting request, not two.
    const stop = wakeServer((state) => {
      if (state === "ready") void signInProviders().then((p) => { if (active) setAvailable(p.github); });
    });
    return () => { active = false; stop(); };
  }, []);

  if (account) {
    return (
      <div className="flex shrink-0 items-center gap-2 text-sm">
        <span className="hidden items-center gap-1.5 text-muted sm:flex"><UserRound aria-hidden="true" className="size-4" />{account.login}</span>
        <Button variant="ghost" size="sm" onClick={() => { void signOut().then(() => window.location.assign("/")); }}>
          <LogOut aria-hidden="true" className="size-4" />Sign out
        </Button>
      </div>
    );
  }
  if (!available) return null;
  return (
    <div className="flex shrink-0 items-center gap-2">
      {error && <span role="alert" className="text-xs text-danger">{error}</span>}
      <Button variant="secondary" size="sm" loading={busy} aria-label="Sign in with GitHub"
        title="Optional. Keeps your games, findings and ratings when you switch devices or clear this browser."
        onClick={() => {
          setBusy(true);
          setError(null);
          startGitHubSignIn().catch((e) => {
            setBusy(false);
            setError(e instanceof ApiError ? e.message : "Could not start sign-in.");
          });
        }}>
        <LogIn aria-hidden="true" className="size-4" /><span className="sm:hidden">Sign in</span><span className="hidden sm:inline">Sign in with GitHub</span>
      </Button>
    </div>
  );
}

function Header() {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface/90 backdrop-blur">
      <Container className="flex items-center gap-3 py-3 sm:gap-6">
        <Link to="/" aria-label="ChessLab home" className="flex items-center gap-2.5 text-ink no-underline hover:text-ink">
          <BrandMark />
          <span className="text-xl font-extrabold tracking-tight">ChessLab</span>
        </Link>
        <span className="hidden font-mono text-[11px] tracking-[0.16em] text-muted uppercase lg:inline">tactics laboratory</span>
        <ServerStatus />
        <AccountControl />
      </Container>
      <nav aria-label="Main" className="border-t border-line/60">
        <Container className="flex gap-1 overflow-x-auto [scrollbar-width:none]">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to}
              className={({ isActive }) => cn(
                "flex shrink-0 items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium no-underline transition-colors",
                isActive ? "border-brand-400 text-ink" : "border-transparent text-muted hover:text-ink",
              )}>
              <Icon aria-hidden="true" className="size-4" />
              {label}
            </NavLink>
          ))}
        </Container>
      </nav>
    </header>
  );
}

function OfflineBanner() {
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
  if (online) return null;
  return (
    <p className="flex items-center justify-center gap-2 border-b border-danger/30 bg-danger/10 px-4 py-2 text-sm text-danger" role="status">
      <WifiOff aria-hidden="true" className="size-4" />
      You are offline. Your game is safe; saving will retry when you reconnect.
    </p>
  );
}

async function deleteMyData(signedIn: boolean) {
  const what = signedIn
    ? "Delete your account and all its games, findings and practice history, on every device? This cannot be undone."
    : "Delete all your games, findings and practice history? This cannot be undone.";
  if (!window.confirm(what)) return;
  await api("/v1/me/data", { method: "DELETE" });
  forgetGuest(); // also forgets the signed-in account (P15.13)
  clearSavedGame(); // an unfinished game in this browser belongs to the deleted guest too
  window.location.assign("/");
}

function Footer() {
  const account = useAccount();
  return (
    <footer className="mt-16 border-t border-line bg-panel">
      <Container className="flex flex-wrap items-center justify-between gap-4 py-6 text-sm text-muted">
        <p className="max-w-xl">
          {account
            ? `Signed in as ${account.login}: your data follows your GitHub account to any device.`
            : "Your data is tied to this browser. Clearing site data loses access to it, unless you sign in."}
        </p>
        <Button variant="danger" size="sm" onClick={() => void deleteMyData(account !== null)}>
          <Trash2 aria-hidden="true" className="size-4" />
          Delete my data
        </Button>
      </Container>
    </footer>
  );
}

export function AppLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <OfflineBanner />
      <main className="flex-1">
        <Container className="py-8 sm:py-10">{children}</Container>
      </main>
      <Footer />
    </div>
  );
}

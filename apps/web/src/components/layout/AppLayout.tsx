import { Activity, BookOpen, FlaskConical, Library, Swords, Target, Trash2, Upload, WifiOff } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { api, forgetGuest } from "../../api/client";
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

function Header() {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface/90 backdrop-blur">
      <Container className="flex items-center gap-6 py-3">
        <Link to="/" aria-label="ChessLab home" className="flex items-center gap-2.5 text-ink no-underline hover:text-ink">
          <BrandMark />
          <span className="text-xl font-extrabold tracking-tight">ChessLab</span>
        </Link>
        <span className="hidden font-mono text-[11px] tracking-[0.16em] text-muted uppercase lg:inline">tactics laboratory</span>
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

async function deleteMyData() {
  if (!window.confirm("Delete all your games, findings and practice history? This cannot be undone.")) return;
  await api("/v1/me/data", { method: "DELETE" });
  forgetGuest();
  clearSavedGame(); // an unfinished game in this browser belongs to the deleted guest too
  window.location.assign("/");
}

function Footer() {
  return (
    <footer className="mt-16 border-t border-line bg-panel">
      <Container className="flex flex-wrap items-center justify-between gap-4 py-6 text-sm text-muted">
        <p className="max-w-xl">Your data is tied to this browser. Clearing site data loses access to it.</p>
        <Button variant="danger" size="sm" onClick={deleteMyData}>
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

import type { LucideIcon } from "lucide-react";
import { AlertTriangle, Info, RotateCcw } from "lucide-react";
import { type ComponentProps, type ReactNode, useEffect, useState } from "react";
import { cn } from "../../lib/cn";

/** `level` 1 when the empty state is the whole page (it then carries the page heading). */
export function EmptyState({ icon: Icon, title, description, action, level = 2 }: { icon: LucideIcon; title: string; description: ReactNode; action?: ReactNode; level?: 1 | 2 }) {
  const Heading = level === 1 ? "h1" : "h2";
  return (
    <div className="flex flex-col items-center rounded-card border border-dashed border-line bg-card px-6 py-12 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-brand-50 text-brand-400">
        <Icon aria-hidden="true" className="size-6" />
      </span>
      <Heading className="mt-4 text-lg font-semibold">{title}</Heading>
      <p className="mt-1 max-w-sm text-sm text-muted">{description}</p>
      {action && <div className="mt-5 flex flex-wrap justify-center gap-3">{action}</div>}
    </div>
  );
}

export function Skeleton({ className, ...rest }: ComponentProps<"div">) {
  return <div aria-hidden="true" className={cn("animate-pulse rounded-md bg-line", className)} {...rest} />;
}

/** "Loading..." with a spinner. After a few seconds it explains why: the free API sleeps when idle. */
export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(t);
  }, []);
  return (
    <div className="py-10" role="status">
      <p className="flex items-center gap-3 text-sm text-muted">
        <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
        {children}
      </p>
      {slow && (
        <p className="mt-3 max-w-md text-xs text-muted">
          Still working. The server runs on a free plan and sleeps when nobody uses it; waking up can take about a minute.
        </p>
      )}
    </div>
  );
}

/** A page that could not load: what went wrong and a way to try again. */
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center rounded-card border border-danger/30 bg-card px-6 py-12 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-danger/10 text-danger">
        <AlertTriangle aria-hidden="true" className="size-6" />
      </span>
      <h1 className="mt-4 text-lg font-semibold">Something went wrong</h1>
      <p className="mt-1 max-w-sm text-sm text-muted">{message}</p>
      <button onClick={onRetry ?? (() => window.location.reload())}
        className="mt-5 inline-flex h-10 cursor-pointer items-center gap-2 rounded-lg border border-line bg-raised px-4 text-sm font-medium text-ink hover:border-brand-600">
        <RotateCcw aria-hidden="true" className="size-4" />Try again
      </button>
    </div>
  );
}

export function Alert({ tone = "danger", children, className }: { tone?: "danger" | "info"; children: ReactNode; className?: string }) {
  const Icon = tone === "danger" ? AlertTriangle : Info;
  return (
    <div role={tone === "danger" ? "alert" : "status"}
      className={cn("flex items-start gap-3 rounded-lg border px-4 py-3 text-sm",
        tone === "danger" ? "border-danger/40 bg-danger/10 text-danger" : "border-accent-700/50 bg-accent-500/10 text-accent-300", className)}>
      <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

export function Badge({ tone = "neutral", children, className }: { tone?: "neutral" | "brand" | "accent" | "danger"; children: ReactNode; className?: string }) {
  const tones = {
    neutral: "border-line bg-raised text-muted",
    brand: "border-brand-700 bg-brand-50 text-brand-300",
    accent: "border-accent-700/60 bg-accent-500/10 text-accent-300",
    danger: "border-danger/40 bg-danger/10 text-danger",
  };
  return <span className={cn("inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium", tones[tone], className)}>{children}</span>;
}

/** A labelled number, like a readout on an instrument. */
export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-panel px-4 py-3">
      <p className="text-xs font-semibold tracking-[0.12em] text-muted uppercase">{label}</p>
      <p className="mt-1 font-mono text-2xl text-ink tabular-nums">{value}</p>
      {note && <p className="mt-0.5 text-xs text-muted">{note}</p>}
    </div>
  );
}

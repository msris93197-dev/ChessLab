import type { LucideIcon } from "lucide-react";
import { AlertTriangle, Info } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import { cn } from "../../lib/cn";

export function EmptyState({ icon: Icon, title, description, action }: { icon: LucideIcon; title: string; description: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center rounded-card border border-dashed border-line bg-card px-6 py-12 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-brand-50 text-brand-400">
        <Icon aria-hidden="true" className="size-6" />
      </span>
      <h2 className="mt-4 text-lg font-semibold">{title}</h2>
      <p className="mt-1 max-w-sm text-sm text-muted">{description}</p>
      {action && <div className="mt-5 flex flex-wrap justify-center gap-3">{action}</div>}
    </div>
  );
}

export function Skeleton({ className, ...rest }: ComponentProps<"div">) {
  return <div aria-hidden="true" className={cn("animate-pulse rounded-md bg-line", className)} {...rest} />;
}

/** "Loading..." with a spinner. The text stays for screen readers and tests. */
export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <p className="flex items-center gap-3 py-10 text-sm text-muted" role="status">
      <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
      {children}
    </p>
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

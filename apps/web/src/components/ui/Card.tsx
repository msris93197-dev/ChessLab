import type { ComponentProps, ReactNode } from "react";
import { cn } from "../../lib/cn";

export function Card({ className, ...rest }: ComponentProps<"div">) {
  return <div className={cn("rounded-card border border-line bg-card shadow-sm shadow-black/30", className)} {...rest} />;
}

/** A card with a small uppercase label bar, like an instrument panel. */
export function Panel({ title, actions, className, children }: { title?: ReactNode; actions?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <Card className={cn("overflow-hidden", className)}>
      {(title || actions) && (
        <div className="flex items-center justify-between gap-3 border-b border-line bg-panel px-4 py-2.5">
          {title && <h2 className="text-xs font-semibold tracking-[0.12em] text-muted uppercase">{title}</h2>}
          {actions}
        </div>
      )}
      <div className="p-4">{children}</div>
    </Card>
  );
}

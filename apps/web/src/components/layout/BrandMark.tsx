import { cn } from "../../lib/cn";

// A 2x2 board square with a knight's L traced across it. Decorative: the name always sits beside it.
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn("size-8 shrink-0", className)}>
      <rect x="1" y="1" width="30" height="30" rx="7" fill="var(--color-card)" stroke="var(--color-line)" />
      <rect x="6" y="6" width="10" height="10" rx="1.5" fill="var(--color-brand-500)" />
      <rect x="16" y="16" width="10" height="10" rx="1.5" fill="var(--color-brand-500)" />
      <rect x="16" y="6" width="10" height="10" rx="1.5" fill="var(--color-brand-50)" />
      <rect x="6" y="16" width="10" height="10" rx="1.5" fill="var(--color-brand-50)" />
      <path d="M11 11 V21 H21" fill="none" stroke="var(--color-accent-500)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="21" cy="21" r="2.4" fill="var(--color-accent-500)" />
    </svg>
  );
}

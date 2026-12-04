import { cn } from "../../lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg" | "icon";

const variantClasses: Record<ButtonVariant, string> = {
  primary: "bg-brand-500 text-surface hover:bg-brand-400 hover:text-surface",
  secondary: "border border-line bg-raised text-ink hover:border-brand-600 hover:text-ink",
  ghost: "text-ink hover:bg-ink/5 hover:text-ink",
  danger: "border border-danger/40 text-danger hover:bg-danger/10 hover:text-danger",
};

const sizeClasses: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-sm",
  md: "h-10 px-4 text-sm",
  lg: "h-12 px-6 text-base",
  icon: "size-10",
};

export function buttonClasses(variant: ButtonVariant = "primary", size: ButtonSize = "md", className?: string) {
  return cn(
    "inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg font-medium no-underline transition-colors",
    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-400",
    "disabled:pointer-events-none disabled:opacity-50",
    variantClasses[variant],
    sizeClasses[size],
    className,
  );
}

export const fieldClasses = cn(
  "h-10 w-full rounded-lg border border-line bg-panel px-3 text-sm text-ink",
  "placeholder:text-muted",
  "focus:border-brand-500 focus:ring-2 focus:ring-brand-500/25 focus:outline-none",
  "disabled:cursor-not-allowed disabled:opacity-50",
);

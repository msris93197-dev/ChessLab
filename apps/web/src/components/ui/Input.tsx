import { useId, type ComponentProps } from "react";
import { cn } from "../../lib/cn";
import { fieldClasses } from "./styles";

type InputProps = ComponentProps<"input"> & { label?: string; hint?: string; error?: string };

export function Input({ label, hint, error, id, className, ...rest }: InputProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const noteId = `${inputId}-note`;
  return (
    <div className="flex flex-col gap-1.5">
      {label && <label htmlFor={inputId} className="text-sm font-medium text-ink">{label}</label>}
      <input id={inputId} aria-invalid={error ? true : undefined} aria-describedby={error || hint ? noteId : undefined}
        className={cn(fieldClasses, error && "border-danger focus:border-danger focus:ring-danger/20", className)} {...rest} />
      {(error || hint) && <p id={noteId} className={cn("text-xs", error ? "text-danger" : "text-muted")}>{error ?? hint}</p>}
    </div>
  );
}

import { ChevronDown } from "lucide-react";
import { useId, type ComponentProps } from "react";
import { cn } from "../../lib/cn";
import { fieldClasses } from "./styles";

type SelectProps = ComponentProps<"select"> & { label: string };

export function Select({ label, id, className, children, ...rest }: SelectProps) {
  const generatedId = useId();
  const selectId = id ?? generatedId;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={selectId} className="text-sm font-medium text-ink">{label}</label>
      <div className="relative">
        <select id={selectId} className={cn(fieldClasses, "cursor-pointer appearance-none pr-9", className)} {...rest}>
          {children}
        </select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted" />
      </div>
    </div>
  );
}

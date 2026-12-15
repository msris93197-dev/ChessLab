import type { MoveClass } from "../game/moveClasses";
import { MARK } from "../game/moveMarks";
import { cn } from "../lib/cn";

// P16.04: marks maps a ply to its class; the symbol is shown, screen readers hear the word.
type Props = { sans: string[]; current?: number; onSelect?: (ply: number) => void; highlight?: number[]; marks?: Record<number, MoveClass> };

const MARK_COLOUR: Record<MoveClass, string> = { inaccuracy: "text-accent-300", mistake: "text-[#e9a15f]", blunder: "text-danger" };

export function MoveList({ sans, current, onSelect, highlight = [], marks = {} }: Props) {
  const rows: { n: number; white: number; black?: number }[] = [];
  for (let i = 0; i < sans.length; i += 2) rows.push({ n: i / 2 + 1, white: i, black: i + 1 < sans.length ? i + 1 : undefined });
  const cell = (ply?: number) =>
    ply === undefined ? <td /> : (
      <td className="py-0.5">
        <button
          className={cn(
            "cursor-pointer rounded px-2 py-0.5 text-left font-mono text-sm transition-colors",
            ply === current ? "bg-brand-500/20 text-brand-300 ring-1 ring-brand-600" : "text-ink hover:bg-ink/5",
            highlight.includes(ply) && ply !== current && "text-accent-300 underline decoration-danger decoration-wavy underline-offset-4",
          )}
          onClick={() => onSelect?.(ply)}
          aria-current={ply === current ? "step" : undefined}
        >
          {sans[ply]}
          {marks[ply] && (
            <>
              <span aria-hidden="true" className={cn("ml-0.5 font-semibold", MARK_COLOUR[marks[ply]])}>{MARK[marks[ply]]}</span>
              <span className="sr-only"> ({marks[ply]})</span>
            </>
          )}
        </button>
      </td>
    );
  if (sans.length === 0) return <p className="text-sm text-muted">No moves yet.</p>;
  return (
    <div className="max-h-80 overflow-y-auto">
      <table className="w-full border-collapse" aria-label="Moves">
        <tbody>
          {rows.map((r) => (
            <tr key={r.n} className="odd:bg-panel/60">
              <th scope="row" className="w-10 pr-2 text-right font-mono text-xs font-normal text-muted">{r.n}.</th>
              {cell(r.white)}
              {cell(r.black)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

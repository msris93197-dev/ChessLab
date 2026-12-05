import { Button } from "./ui/Button";

type Props = { color: "w" | "b"; onPick: (piece: "q" | "r" | "b" | "n") => void; onCancel: () => void };

const PIECES = [
  { id: "q", name: "Queen", w: "♕", b: "♛" },
  { id: "r", name: "Rook", w: "♖", b: "♜" },
  { id: "b", name: "Bishop", w: "♗", b: "♝" },
  { id: "n", name: "Knight", w: "♘", b: "♞" },
] as const;

export function PromotionDialog({ color, onPick, onCancel }: Props) {
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="promo-title" onKeyDown={(e) => e.key === "Escape" && onCancel()}
      className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-card border border-line bg-card p-6 shadow-2xl shadow-black/60">
        <h2 id="promo-title" className="font-serif text-xl font-medium">Promote pawn to</h2>
        <div className="mt-4 grid grid-cols-4 gap-2">
          {PIECES.map((p) => (
            <button key={p.id} onClick={() => onPick(p.id)} aria-label={p.name} autoFocus={p.id === "q"}
              className="flex cursor-pointer flex-col items-center gap-1 rounded-lg border border-line bg-panel py-3 text-xs text-muted transition-colors hover:border-brand-500 hover:text-ink">
              <span className="text-4xl leading-none text-ink">{p[color]}</span>
              {p.name}
            </button>
          ))}
        </div>
        <Button variant="ghost" size="sm" className="mt-4" onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  );
}

import type { Chess, Square } from "chess.js";
import { type FormEvent, useState } from "react";
import { parseTypedMove } from "../game/chessHelpers";
import { Button } from "./ui/Button";
import { Input } from "./ui/Input";

type Props = {
  getChess: () => Chess;
  /** Why a move cannot be played right now (engine thinking, game over), or null. The field stays enabled and
   *  focused: disabling it would throw keyboard users' focus away after every move. */
  blocked: string | null;
  onMove: (from: Square, to: Square, promotion?: string) => void;
};

/** P15.11: play by typing (SAN or UCI). Calls the same move handler as dragging, so the board needs no pointer. */
export function MoveInput({ getChess, blocked, onMove }: Props) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (blocked) {
      setError(blocked);
      return;
    }
    const result = parseTypedMove(getChess(), text);
    if ("error" in result) {
      setError(result.error); // keep the text so it can be corrected
      return;
    }
    setError(null);
    setText("");
    onMove(result.from, result.to, result.promotion);
  }

  return (
    <form onSubmit={submit} className="mt-4 flex flex-col gap-2">
      <div className="flex items-end gap-2">
        <div className="flex-1">
          <Input label="Type your move" value={text} onChange={(e) => { setText(e.target.value); setError(null); }}
            autoComplete="off" autoCapitalize="off" spellCheck={false}
            placeholder="Nf3, exd5, O-O or g1f3" className="font-mono" aria-invalid={error ? true : undefined} />
        </div>
        <Button type="submit" variant="secondary">Play</Button>
      </div>
      <p role="alert" className="min-h-5 text-sm text-danger">{error}</p>
    </form>
  );
}

# Accessibility (P14.01, checked 2026-12-05)

## How it was checked
- **Automated:** axe-core 4.10 (the engine behind Lighthouse's accessibility audit) with the WCAG 2.0/2.1 A and AA rules plus best practices, on every page: Home, Play (setup and in a game), Review/Demo, Import, My games, Practice, Progress, Methodology and the 404 page.
- **Keyboard only:** Tab through every page; on Play, pick the side with the arrow keys, choose the opponent, start with Enter, then Resign and reach "Review game" without a mouse.
- **Contrast:** checked by axe on the dark theme (no contrast violations). Body text `#e7e8ee` and muted text `#9096a6` on the `#0e0f13` background; primary buttons use dark text on sage green.

## Results
- axe: **0 violations on all pages** after these fixes:
  - added a page heading where one was missing (Play during a game, the empty My games page, the 404 page);
  - gave the Progress table's first column header an accessible name.
- Keyboard: every link, button, radio, select and form field is reachable in a logical order, with a visible focus ring (`:focus-visible`, 2 px).
- The promotion dialog focuses the Queen button first, works with Tab and Enter, and closes with Escape.
- Live regions: game status, practice feedback and import progress use `aria-live="polite"`; errors use `role="alert"`.
- The offline banner and the "server is waking up" message are announced as status messages.

## Typed moves (P15.11, checked 2026-12-14)
react-chessboard 4 has no keyboard move input, so Play and Practice have a **"Type your move"** field under the board. It calls the same move handler as dragging, so the whole app, including playing a full game, works with the keyboard only.

- **Notation:** SAN (`Nf3`, `exd5`, `O-O`, `e8=Q`; lower-case piece letters such as `nf3` and castling with zeros `0-0` are accepted too) and UCI (`g1f3`, `e7e8q`). A promotion typed without a piece (`e8`, `e7e8`) opens the usual promotion dialog.
- **Errors** are announced (`role="alert"`) and the field keeps the text so it can be corrected: "Ke5 is not a legal move here.", "Nd2 is ambiguous: write Nbd2 or Nfd2."
- **Focus** stays in the field after each move. While the engine is thinking the field stays enabled and explains "Wait for the engine's move." instead of being disabled, because disabling it would throw keyboard focus away after every move.
- **Announcements:** the engine's reply is read out in an `aria-live` region ("Stockfish · Casual played Nc6"); in Practice the feedback names the opponent's reply ("Good! Your opponent replied Kd7. Keep going.").

**Automated checks** (Playwright with `@axe-core/playwright`, WCAG 2.0/2.1 A and AA plus best practices):
- In CI (`e2e/play.spec.ts`, no backend needed): a keyboard-only game (start, three typed moves in SAN, lower-case SAN and UCI, an illegal move, resign, review), the engine-move announcement, and an axe scan of Play in a game with an error shown.
- With the full local stack (`e2e/fullstack.spec.ts`): a typed move in a practice exercise, and an axe scan of **every page** (Home, Play setup, Demo, Import, My games, Practice, Progress, Methodology, 404).
- Result on 2026-12-14: **0 violations**. The every-page scan found one regression since P14.01, now fixed: the Practice concept picker (P15.04) had no level-one heading.

## Flip, take back and the clock (P15.12)
- "Flip board" is a toggle button (`aria-pressed`); "Take back" is a normal button, disabled (not hidden) while the engine is thinking or there is nothing to take back, so its place in the Tab order does not jump.
- After a take back, the live region says "Move taken back. Your turn." instead of repeating the engine's older move.
- The clock is `role="timer"`, which screen readers do not announce on every tick. It turns red under 30 seconds; the time is always shown as text too, so colour is not the only signal.

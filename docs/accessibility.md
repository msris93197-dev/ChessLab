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

## Known limitation
Moving pieces on the board needs a pointer or touch. react-chessboard 4 has no keyboard move input. Every other part of the app works with the keyboard, and the Methodology page states this limitation. A future version could add a "type your move" field (for example `Nf3`) that uses the same move handler.

# Third-party notices

ChessLab is licensed under the GNU General Public License v3 (see `LICENSE`). It uses the work of others, listed below with their licences.

## In the original app (tag `original-app`, removed from the main branch in P14.04)

| Component | Version | Licence | Source | Used for |
|---|---|---|---|---|
| chess.js (copy in `js/chess.js`, slightly modified) | 0.x | BSD-2-Clause | https://github.com/jhlywa/chess.js | Move rules and legal moves |
| chessboard.js | 1.0.0 (unpkg CDN) | MIT | https://github.com/oakmac/chessboardjs | Drag-and-drop board |
| jQuery | 3.5.1 (code.jquery.com) | MIT | https://jquery.com | Page scripting (needed by chessboard.js) |
| Bootstrap | 4.4.1 (stackpath CDN) | MIT | https://getbootstrap.com | Layout and collapsible panels |
| Font Awesome (kit) | kit 5b14db5f0b | Free: icons CC BY 4.0, fonts SIL OFL 1.1, code MIT | https://fontawesome.com/license/free | Loaded but not used |
| Google Material Icons | font from Google Fonts | Apache 2.0 | https://github.com/google/material-design-icons | Loaded but not used |
| Sunfish piece-square tables | n/a | GPLv3 | https://github.com/thomasahle/sunfish | Engine evaluation (`js/main.js`) |
| Chess piece images (`img/chesspieces/wikipedia`) | n/a | To confirm on the original Wikimedia Commons file pages before release | https://commons.wikimedia.org/wiki/Category:PNG_chess_pieces/Standard_transparent | Piece pictures |
| Board interaction code | n/a | MIT (chessboard.js examples) | https://chessboardjs.com/examples#5000 | Hover highlights and drag handling (`js/main.js` from line 571) |

### Status after P14.04 (old app removed)

- The old page (`index.html`, `css/`, `js/`, `img/`) was deleted in P14.04; it remains available through the `original-app` tag. chessboard.js, jQuery, Bootstrap, Font Awesome, Material Icons and the Wikipedia piece images are therefore no longer shipped.
- The only part still shipped is the original engine: `apps/web/public/legacy-engine/chess-legacy.js` (the modified chess.js copy) and `legacy-engine.js` (Sunfish-derived piece-square tables, GPLv3). The chess.js BSD-2-Clause licence header has been restored at the top of `chess-legacy.js`.

## In the current app

Versions recorded from `apps/web/package-lock.json`, `services/backend/uv.lock`, `data/manifests/`, and the backend Docker image (`debian:bookworm`).

| Component | Version | Licence | Source | Used for |
|---|---|---|---|---|
| Stockfish (Debian package in the backend image) | 15.1 | GPLv3 | https://github.com/official-stockfish/Stockfish | Server analysis |
| `stockfish` (`stockfish.js` WASM) | 19.0.1 | GPLv3 | https://github.com/nmrugg/stockfish.js | In-browser opponent |
| `python-chess` (`chess`) | 1.11.2 | GPLv3 | https://github.com/niklasf/python-chess | Rules, PGN, engine I/O |
| `chess.js` | 1.4.0 | BSD-2-Clause | https://github.com/jhlywa/chess.js | Browser rules |
| `react-chessboard` | 4.7.3 | MIT | https://github.com/Clariity/react-chessboard | Board UI |
| Lichess puzzle database | `lichess-puzzles-2026-12-22-seed42` (12,952 rows; `lichess-puzzles-2026-12-03-seed42`, 3,982 rows, before P16.14) | CC0 | https://database.lichess.org/#puzzles | Practice exercises |
| Tailwind CSS (`tailwindcss`, `@tailwindcss/vite`) | 4.3.5 | MIT | https://tailwindcss.com | Styling |
| `lucide-react` | 1.87.0 | ISC | https://lucide.dev | UI icons |
| `@fontsource-variable/inter`, `@fontsource-variable/newsreader` | 5.3.0 | SIL OFL 1.1 | https://fontsource.org | Self-hosted fonts |
| FastAPI (`0.165.0`), SQLAlchemy (`2.1.9`), Alembic (`1.20.1`), Pydantic (`2.14.4`), React (`19.3.1`), Vite (`8.3.8`), React Router (`6.30.6`), `clsx` (`2.1.1`), `tailwind-merge` (`3.7.3`) | see lockfiles | MIT / BSD | project websites | Frameworks & utilities |

## Why GPLv3

Stockfish, stockfish.js, python-chess and the Sunfish tables are all GPLv3. Using the same licence for ChessLab keeps everything compatible, and the code stays open source.

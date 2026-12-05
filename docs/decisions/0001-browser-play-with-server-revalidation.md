# ADR 0001: Play in the browser, re-validate the finished game on the server

Date: 2026-12-05 (records the decision taken in P4 and P6) · Status: accepted

## Context
ChessLab needs a playable game against an engine, but the product's value is in what happens after the game: review, practice and progress. A server-run game loop would cost server CPU for every move (Stockfish on Render's free 0.1-CPU instance), add a request per move, and need engine-turn jobs and protection against two moves racing for the same position. There is no opponent to cheat against in single-player.

## Decision
The browser runs the whole game: chess.js for the rules and Stockfish (WASM, in a Web Worker) or the original minimax engine as the opponent. When the game ends, the browser sends the PGN to `POST /v1/games`, and the server parses and re-validates every move (`parse_single`) before storing it and queueing its analysis.

## Alternatives considered
- Server-authoritative game loop (one request and one engine job per move): correct but slow, costly on the free plan, and complex (engine-turn jobs, revision races).
- Trust the browser completely: simpler, but stored games feed analysis, practice and evaluation, so invalid games would poison everything downstream.

## Consequences
- Play works with the API asleep or down, and an engine reply takes the configured move time plus about 50 ms (measured in P13.06).
- Server cost is per finished game, not per move.
- The server is the single gate for stored data: illegal PGN gets 422 `INVALID_PGN`, and a double-submitted game is stored once (unique key on owner, source and game fingerprint).
- A player could submit a game they did not really play. That is acceptable: it only affects their own private data.

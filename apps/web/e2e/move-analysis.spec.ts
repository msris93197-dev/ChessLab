import { expect, test, type Page } from "@playwright/test";

// P16.02: every move is checked in the browser with the real Stockfish worker. The API is mocked; it only has to
// hand over the game. Storing the scores on the server comes in P16.03.

const SHORT = "1. f4 e5 2. g4 Qh4# 0-1";
// 80 plies of Stockfish playing itself at a low level, generated on 2026-12-14: long enough to cancel mid-way.
const LONG = "1. d4 e6 2. Nc3 Bb4 3. Qd3 b6 4. Bd2 Bxc3 5. Qxc3 Nf6 6. Bg5 Ba6 7. f3 d5 8. O-O-O Ne4 9. fxe4 Qxg5+ " +
  "10. e3 Bxf1 11. Nf3 Qe7 12. exd5 Be2 13. e4 Bxd1 14. Qc4 Nd7 15. Qxc7 Bxf3 16. Qg3 Bxg2 17. Re1 Bh3 18. Qxg7 O-O-O " +
  "19. d6 Qh4 20. Qg3 Qf6 21. Qxh3 Kb7 22. d5 h5 23. Qd3 Qe5 24. Qb5 exd5 25. Re3 d4 26. Qxe5 Nxe5 27. Re1 Rhg8 " +
  "28. Rf1 d3 29. a3 Rc8 30. c3 Rc6 31. Rf5 Rxd6 32. Rf1 Rd7 33. a4 Rg2 34. Kd1 Rxh2 35. Rg1 h4 36. b3 h3 37. Kc1 d2+ " +
  "38. Kd1 Nd3 39. Kc2 Rg2 40. Ra1 h2 *";

// Real engine searches: CI runners are slower than a laptop, so allow more than the default 30 s.
test.describe.configure({ timeout: 120_000 });

async function mockReview(page: Page, pgn: string) {
  await page.route("**/health/live", (route) => route.fulfill({ json: { status: "ok" } }));
  await page.route("**/v1/auth/providers", (route) => route.fulfill({ json: { github: false } }));
  await page.route("**/v1/sessions", (route) => route.fulfill({ status: 201, json: { token: "guest-token", visitor_id: "v1", expires_at: "2099-01-01T00:00:00Z" } }));
  await page.route("**/v1/games/g1/review", (route) => route.fulfill({ json: {
    game_id: "g1", pgn, initial_fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", player_color: "white",
    analysis_state: "succeeded", pipeline_version: "forks-hanging-v1", engine: "Stockfish 15.1", limits: {},
    positions_total: 2, positions_analyzed: 2, findings: [], is_demo: false,
  } }));
}

test("a review checks every move in the browser", async ({ page }) => {
  await mockReview(page, SHORT);
  await page.goto("/review/g1");
  const result = page.getByTestId("move-analysis-result");
  await expect(result).toContainText("All 4 moves checked in your browser with stockfish.js 19.0.1 lite at depth 14", { timeout: 60_000 });
  // 2. g4?? allows mate in one: a blunder for White (you). Black has none (the engine calls 1...e5 an inaccuracy).
  await expect(result).toContainText(/You: 1 blunder, .* · accuracy \d+%/);
  await expect(result).toContainText(/Opponent: 0 blunders, .* · accuracy \d+%/);
});

test("the move check shows progress, can be cancelled and started again, and the page stays usable", async ({ page }) => {
  await mockReview(page, LONG);
  await page.goto("/review/g1");
  const bar = page.getByRole("progressbar", { name: "Move check progress" });
  await expect(bar).toHaveAttribute("aria-valuemax", "81");
  await expect(page.getByText(/Checking every move in your browser: position \d+ of 81/)).toBeVisible();

  // The engine works in a Web Worker: the board stays usable while it runs.
  await page.getByRole("button", { name: "Next move" }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByText("Move check cancelled.")).toBeVisible();
  await expect(bar).toHaveCount(0);

  await page.getByRole("button", { name: "Check every move" }).click();
  await expect(page.getByTestId("move-analysis-result")).toContainText("All 80 moves checked", { timeout: 90_000 });
});

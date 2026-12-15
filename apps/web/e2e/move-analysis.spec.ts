import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// P16.02-P16.05: every move is checked in the browser with the real Stockfish worker, uploaded, and shown in the review. The API is
// mocked; the server's validation and classes are covered by services/backend/tests/test_move_evals.py.

const SHORT = "1. f4 e5 2. g4 Qh4# 0-1";
// 80 plies of Stockfish playing itself at a low level, generated on 2026-12-14: long enough to cancel mid-way.
const LONG = "1. d4 e6 2. Nc3 Bb4 3. Qd3 b6 4. Bd2 Bxc3 5. Qxc3 Nf6 6. Bg5 Ba6 7. f3 d5 8. O-O-O Ne4 9. fxe4 Qxg5+ " +
  "10. e3 Bxf1 11. Nf3 Qe7 12. exd5 Be2 13. e4 Bxd1 14. Qc4 Nd7 15. Qxc7 Bxf3 16. Qg3 Bxg2 17. Re1 Bh3 18. Qxg7 O-O-O " +
  "19. d6 Qh4 20. Qg3 Qf6 21. Qxh3 Kb7 22. d5 h5 23. Qd3 Qe5 24. Qb5 exd5 25. Re3 d4 26. Qxe5 Nxe5 27. Re1 Rhg8 " +
  "28. Rf1 d3 29. a3 Rc8 30. c3 Rc6 31. Rf5 Rxd6 32. Rf1 Rd7 33. a4 Rg2 34. Kd1 Rxh2 35. Rg1 h4 36. b3 h3 37. Kc1 d2+ " +
  "38. Kd1 Nd3 39. Kc2 Rg2 40. Ra1 h2 *";

// What the "server" answers for SHORT. Its classes deliberately differ from the engine's (1. f4 a mistake), to
// prove the page shows the server's verdict, not its own.
const score = (cp: number | null, mate: number | null = null) => ({ cp, mate });
const STORED = {
  engine: "stockfish.js 19.0.1 lite", search_limit: { depth: 14 }, source: "browser",
  accuracy: { white: 12.3, black: 99.1 },
  plies: [
    { ply: 0, color: "white", san: "f4", uci: "f2f4", before: score(30), after: score(-20), best_uci: "e2e4", best_score: score(30), class: "mistake" },
    { ply: 1, color: "black", san: "e5", uci: "e7e5", before: score(-20), after: score(10), best_uci: "d7d5", best_score: score(-20), class: null },
    { ply: 2, color: "white", san: "g4", uci: "g2g4", before: score(10), after: score(null, -1), best_uci: "f4e5", best_score: score(10), class: "blunder" },
    { ply: 3, color: "black", san: "Qh4#", uci: "d8h4", before: score(null, -1), after: score(null, 0), best_uci: "d8h4", best_score: score(null, -1), class: null },
  ],
};

// Real engine searches: CI runners are slower than a laptop, so allow more than the default 30 s.
test.describe.configure({ timeout: 120_000 });

// P16.05: `saved` may be a list: each GET answers with the next entry (the last one repeats), as the server's mistake
// check fills in the tactics. `reviews` counts how often the page read the review.
async function mockReview(page: Page, pgn: string, { saved = null as unknown, putStatus = 200 } = {}) {
  const uploads: unknown[] = [];
  const answers = Array.isArray(saved) ? saved : [saved];
  let gets = 0;
  const reviews = { count: 0 };
  await page.route("**/health/live", (route) => route.fulfill({ json: { status: "ok" } }));
  await page.route("**/v1/auth/providers", (route) => route.fulfill({ json: { github: false } }));
  await page.route("**/v1/sessions", (route) => route.fulfill({ status: 201, json: { token: "guest-token", visitor_id: "v1", expires_at: "2099-01-01T00:00:00Z" } }));
  await page.route("**/v1/games/g1/review", (route) => { reviews.count += 1; return route.fulfill({ json: {
    game_id: "g1", pgn, initial_fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", player_color: "white",
    analysis_state: "succeeded", pipeline_version: "forks-hanging-v1", engine: "Stockfish 15.1", limits: {},
    positions_total: 2, positions_analyzed: 2, findings: [], is_demo: false,
  } }); });
  await page.route("**/v1/games/g1/move-evals", (route) => {
    if (route.request().method() === "GET") {
      const answer = answers[Math.min(gets++, answers.length - 1)];
      return answer ? route.fulfill({ json: answer })
        : route.fulfill({ status: 404, json: { error: { code: "MOVE_EVALS_NOT_FOUND", message: "Not scored yet." } } });
    }
    uploads.push(route.request().postDataJSON());
    return putStatus === 200 ? route.fulfill({ json: STORED })
      : route.fulfill({ status: putStatus, json: { error: { code: "INTERNAL", message: "Something went wrong." } } });
  });
  return Object.assign(uploads, { reviews });
}

test("a review checks every move in the browser, uploads the scores and shows the server's classes", async ({ page }) => {
  const uploads = await mockReview(page, SHORT);
  await page.goto("/review/g1");
  const accuracy = page.getByTestId("accuracy");
  await expect(accuracy).toContainText("You (white)12%accuracy1 blunder · 1 mistake · 0 inaccuracies", { timeout: 60_000 });
  await expect(page.getByText("Scores saved with this game.", { exact: false })).toBeVisible();

  expect(uploads).toHaveLength(1);
  const upload = uploads[0] as { engine: string; search_limit: unknown; plies: Record<string, unknown>[] };
  expect(upload.engine).toBe("stockfish.js 19.0.1 lite");
  expect(upload.search_limit).toEqual({ depth: 14 });
  expect(upload.plies.map((p) => p.ply)).toEqual([0, 1, 2, 3]);
  expect(Object.keys(upload.plies[0]).sort()).toEqual(["after", "before", "best_uci", "ply"]); // no class: the server decides
  expect(upload.plies[3].after).toEqual({ cp: null, mate: 0 }); // Qh4# is checkmate
  expect(upload.plies[1].after).toEqual(upload.plies[2].before);
});

test("saved scores are shown without running the engine again", async ({ page }) => {
  const uploads = await mockReview(page, SHORT, { saved: STORED });
  await page.goto("/review/g1");
  await expect(page.getByTestId("accuracy")).toContainText("1 blunder · 1 mistake");
  await expect(page.getByText("Scores saved with this game.", { exact: false })).toBeVisible();
  await expect(page.getByRole("progressbar", { name: "Move check progress" })).toHaveCount(0);
  expect(uploads).toHaveLength(0);
});

test("the move check shows progress, can be cancelled and started again, and the page stays usable", async ({ page }) => {
  await mockReview(page, LONG, { putStatus: 500 });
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
  // The upload failed: the browser's own result is shown, and the page says so.
  await expect(page.getByText("The scores could not be saved, so they will be checked again next time.", { exact: false }))
    .toBeVisible({ timeout: 90_000 });
  await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(80);
});

test("every mistake is marked, with the best move, a graph and a table, and no axe violations", async ({ page }) => {
  await mockReview(page, SHORT, { saved: STORED });
  await page.goto("/review/g1");
  const moves = page.getByRole("table", { name: "Moves" });
  // The symbol (??) is visible but hidden from screen readers, which hear the class instead.
  await expect(moves.getByRole("button", { name: "g4 (blunder)" })).toBeVisible();
  await expect(moves.getByRole("button", { name: "f4 (mistake)" })).toBeVisible();
  await expect(moves.getByRole("button", { name: "e5", exact: true })).toBeVisible();
  await expect(moves.getByRole("button", { name: "g4 (blunder)" })).toHaveText("g4?? (blunder)");

  await moves.getByRole("button", { name: "g4 (blunder)" }).click();
  const details = page.getByTestId("move-details");
  await expect(details).toContainText("2. g4?? blunder");
  await expect(details).toContainText("Score after the move: #−1. Best was fxe5 (+0.10).");

  // Clicking the graph selects a move too.
  await page.getByTestId("graph-move-0").click();
  await expect(details).toContainText("1. f4? mistake");
  await expect(details).toContainText("Best was e4 (+0.30).");

  // The table carries the graph's data for keyboard and screen-reader users.
  await page.getByText("Show the graph as a table").click();
  const table = page.getByRole("table", { name: "Score after every move, from White's point of view" });
  await expect(table.getByRole("row")).toHaveCount(5); // header + 4 moves
  await expect(table.getByRole("row").nth(3)).toContainText("2.g4#−1Blunder ??fxe5");
  await table.getByRole("button", { name: "Show move 1… e5" }).click();
  await expect(details).toHaveCount(0); // e5 is not a mistake: nothing to explain

  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
  expect(result.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
});

test("the tactic behind each of my mistakes appears once the server has checked it", async ({ page }) => {
  const waiting = { ...STORED, coverage: { mistakes: 2, checked: 0, named: 0 },
    plies: STORED.plies.map((p) => ({ ...p, checked: false, tactic: null })) };
  const labelled = { ...STORED, coverage: { mistakes: 2, checked: 2, named: 1 },
    plies: STORED.plies.map((p) => ({ ...p, checked: p.class !== null, tactic: p.ply === 2 ? "hanging_piece" : null })) };
  const { reviews } = await mockReview(page, SHORT, { saved: [waiting, labelled] });
  await page.goto("/review/g1");
  await expect(page.getByText("Looking for the tactic behind your mistakes: 0 of 2 checked.")).toBeVisible();
  const moves = page.getByRole("table", { name: "Moves" });
  await moves.getByRole("button", { name: "g4 (blunder)" }).click();
  await expect(page.getByTestId("mistake-tactic")).toHaveText("Looking for the tactic behind this move…");

  // The hook asks again a few seconds later; the labels arrive and the review is read again for the new findings.
  const before = reviews.count;
  await expect(page.getByTestId("mistake-tactic")).toHaveText("Tactic: Hanging piece. The finding above shows the line that proves it.");
  await expect(page.getByText("A tactic was named for 1 of your 2 mistakes.")).toBeVisible();
  await expect.poll(() => reviews.count).toBeGreaterThan(before);

  await moves.getByRole("button", { name: "f4 (mistake)" }).click();
  await expect(page.getByTestId("mistake-tactic")).toHaveText("No pattern identified: the engine prefers e4.");
  await moves.getByRole("button", { name: "Qh4#" }).click(); // the opponent's moves are not explained
  await expect(page.getByTestId("mistake-tactic")).toHaveCount(0);
});

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

// Runs against `npm run dev` (see playwright.config.ts). No backend is needed to play a game.

test("guest playing Black receives a legal engine opening move", async ({ page }) => {
    await page.goto("/play");
    await page.getByLabel("Black").check();
    await page.getByRole("button", { name: "Start game" }).click();
    const moves = page.getByRole("table", { name: "Moves" }).getByRole("button");
    await expect(moves).toHaveCount(1, { timeout: 20_000 }); // Stockfish (WASM, in a worker) moved first
    await expect(page.getByText("Black to move.")).toBeVisible();
});

test("the original minimax engine still plays", async ({ page }) => {
    await page.goto("/play");
    await page.getByLabel("Black").check();
    await page.getByLabel("Opponent").selectOption("legacy");
    await page.getByRole("button", { name: "Start game" }).click();
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(1, { timeout: 30_000 });
});

test("deep links load the app (SPA routing)", async ({ page }) => {
    await page.goto("/methodology");
    await expect(page.getByRole("main").getByText("How ChessLab works", { exact: true })).toBeVisible();
});

test("an unfinished game survives a reload", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).click();
    const moves = page.getByRole("table", { name: "Moves" }).getByRole("button");
    // e3, Nf3 and Nc3 stay legal whatever the engine replies in the first moves.
    for (const [i, [from, to]] of [["e2", "e3"], ["g1", "f3"], ["b1", "c3"]].entries()) {
        await page.locator(`[data-square="${from}"]`).click();
        await page.locator(`[data-square="${to}"]`).click();
        await expect(moves).toHaveCount(2 * (i + 1), { timeout: 20_000 }); // our move + the engine's reply
    }
    const before = await moves.allTextContents();
    await page.reload();
    await expect(page.getByText("You have an unfinished game")).toBeVisible();
    await page.getByRole("button", { name: "Resume game" }).click();
    await expect(moves).toHaveCount(6);
    expect(await moves.allTextContents()).toEqual(before);
    await expect(page.locator('[data-square="c3"] [data-piece="wN"]')).toBeVisible(); // the exact position is back
});

test("a resigned game is not offered for resume", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).click();
    await page.locator('[data-square="e2"]').click();
    await page.locator('[data-square="e4"]').click();
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(2, { timeout: 20_000 });
    await page.getByRole("button", { name: "Resign" }).click();
    await page.reload();
    await expect(page.getByRole("button", { name: "Start game" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Resume game" })).toHaveCount(0);
});

test("saved data from an unknown version is ignored", async ({ page }) => {
    await page.goto("/play");
    await page.evaluate(() => localStorage.setItem("chesslab.unfinishedGame",
        JSON.stringify({ version: 99, moves: ["e4"], side: "w", opponentId: "casual" })));
    await page.reload();
    await expect(page.getByRole("button", { name: "Start game" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Resume game" })).toHaveCount(0);
});

test("a game can be played with the keyboard only", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).press("Enter");
    const field = page.getByLabel("Type your move");
    const moves = page.getByRole("table", { name: "Moves" }).getByRole("button");
    // SAN, lower-case SAN and UCI; all stay legal whatever the engine replies.
    for (const [i, move] of ["e3", "nf3", "b1c3"].entries()) {
        await field.fill(move);
        await field.press("Enter");
        await expect(moves).toHaveCount(2 * (i + 1), { timeout: 20_000 }); // our move + the engine's reply
        await expect(field).toBeFocused(); // focus stays in the field for the next move
    }
    await field.fill("Ke5");
    await field.press("Enter");
    await expect(page.getByRole("alert").filter({ hasText: "not a legal move" })).toBeVisible();
    await expect(field).toHaveValue("Ke5"); // kept, so it can be corrected
    await expect(moves).toHaveCount(6);
    await page.getByRole("button", { name: "Resign" }).press("Enter");
    await expect(page.getByRole("button", { name: "Review game" })).toBeVisible();
});

test("the engine's reply is announced", async ({ page }) => {
    await page.goto("/play");
    await page.getByLabel("Black").check();
    await page.getByRole("button", { name: "Start game" }).click();
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(1, { timeout: 20_000 });
    await expect(page.locator("[aria-live=polite]").filter({ hasText: /^Stockfish · Casual played \S+$/ })).toHaveCount(1);
});

test("Play in a game has no axe violations", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).click();
    const field = page.getByLabel("Type your move");
    await field.fill("Ke5");
    await field.press("Enter"); // include the error state in the scan
    await expect(page.getByRole("alert").filter({ hasText: "not a legal move" })).toBeVisible();
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
    expect(result.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
});

test("flip turns the board around", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).click();
    const y = async (sq: string) => (await page.locator(`[data-square="${sq}"]`).boundingBox())!.y;
    expect(await y("e2")).toBeGreaterThan(await y("e7")); // White at the bottom
    await page.getByRole("button", { name: "Flip board" }).click();
    await expect(page.getByRole("button", { name: "Flip board" })).toHaveAttribute("aria-pressed", "true");
    expect(await y("e2")).toBeLessThan(await y("e7"));
});

test("take back undoes your move and the engine's reply, and the saved game follows", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).click();
    const takeBack = page.getByRole("button", { name: "Take back" });
    await expect(takeBack).toBeDisabled(); // nothing to take back yet
    const field = page.getByLabel("Type your move");
    const moves = page.getByRole("table", { name: "Moves" }).getByRole("button");
    for (const [i, move] of ["e3", "Nf3"].entries()) {
        await field.fill(move);
        await field.press("Enter");
        await expect(moves).toHaveCount(2 * (i + 1), { timeout: 20_000 });
    }
    await expect(takeBack).toBeEnabled();
    await takeBack.click();
    await expect(moves).toHaveCount(2);
    await expect(page.locator('[data-square="g1"] [data-piece="wN"]')).toBeVisible(); // the knight is home again
    await expect(page.locator("[aria-live=polite]").filter({ hasText: "Move taken back. Your turn." })).toHaveCount(1);
    await page.reload();
    await page.getByRole("button", { name: "Resume game" }).click();
    await expect(moves).toHaveCount(2);
});

test("with a clock, running out of time loses the game and the PGN says so", async ({ page }) => {
    await page.clock.install();
    await page.goto("/play");
    await page.getByLabel("Clock").selectOption("5");
    await page.getByRole("button", { name: "Start game" }).click();
    const clock = page.getByTestId("your-clock");
    await expect(clock).toHaveText(/^(5:00|4:59)$/);
    const field = page.getByLabel("Type your move");
    await field.fill("e3");
    await field.press("Enter");
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(2, { timeout: 20_000 });
    await page.clock.fastForward("05:01");
    await expect(page.getByText("White lost on time.")).toBeVisible();
    await expect(clock).toHaveText("0:00.0");
    await expect(page.getByRole("button", { name: "Review game" })).toBeVisible();
    const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Export PGN" }).click()]);
    const pgn = await (await download.createReadStream()).toArray().then((c) => Buffer.concat(c).toString());
    expect(pgn).toContain('[Termination "time forfeit"]');
    expect(pgn).toContain('[TimeControl "300"]');
    expect(pgn).toContain('[Result "0-1"]');
});

test("the clock only runs on your turn", async ({ page }) => {
    await page.clock.install();
    await page.goto("/play");
    await page.getByLabel("Black").check();
    await page.getByLabel("Clock").selectOption("10");
    await page.getByRole("button", { name: "Start game" }).click();
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(1, { timeout: 20_000 });
    await page.clock.fastForward("01:00");
    await expect(page.getByTestId("your-clock")).toHaveText(/^8:5\d$/); // a minute of your turn was charged
    const field = page.getByLabel("Type your move");
    await field.fill("e6");
    await field.press("Enter");
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(3, { timeout: 20_000 });
    const after = await page.getByTestId("your-clock").textContent();
    await page.reload();
    await expect(page.getByText(/left on your clock/)).toBeVisible(); // a timed game resumes with its time
    await page.getByRole("button", { name: "Resume game" }).click();
    await expect(page.getByTestId("your-clock")).toHaveText(new RegExp(`^${after!.split(":")[0]}:`));
});

test("the header wakes the server and says when it is ready", async ({ page }) => {
    // A sleeping Render server: the first health check hangs for a while, then answers.
    await page.route("**/health/live", async (route) => {
        await new Promise((r) => setTimeout(r, 2500));
        await route.fulfill({ json: { status: "ok" } });
    });
    await page.goto("/play");
    const pill = page.getByTestId("server-status");
    await expect(pill).toHaveText("Server waking up");
    await expect(page.getByRole("button", { name: "Start game" })).toBeEnabled(); // Play never waits for it
    await expect(pill).toHaveText("Server ready", { timeout: 10_000 });
});

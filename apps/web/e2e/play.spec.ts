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

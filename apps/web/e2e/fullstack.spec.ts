import { expect, test } from "@playwright/test";

// Needs the whole stack: `docker compose up` (db + api + worker) and VITE_API_BASE_URL pointing at the API.
// Journey: play -> finish (resign) -> save -> background analysis -> review -> practice -> progress.

test("play, resign, review, practice", async ({ page }) => {
    await page.goto("/play");
    await page.getByRole("button", { name: "Start game" }).click();
    await page.locator('[data-square="e2"]').click(); // click-to-move: select the pawn...
    await page.locator('[data-square="e4"]').click(); // ...then its destination
    await expect(page.getByRole("table", { name: "Moves" }).getByRole("button")).toHaveCount(2, { timeout: 20_000 });
    await page.getByRole("button", { name: "Resign" }).click();
    await page.getByRole("button", { name: "Review game" }).click();
    await page.getByRole("link", { name: "Open review →" }).click();
    await expect(page.getByText(/Analysed \d+ of \d+ of your moves/)).toBeVisible({ timeout: 60_000 });

    await page.goto("/practice");
    await expect(page.getByText(/Exercise rating/)).toBeVisible({ timeout: 15_000 });
    await page.getByRole("button", { name: "Hint" }).click();
    await expect(page.getByText(/knight move that attacks two pieces/)).toBeVisible();

    await page.goto("/progress");
    await expect(page.getByRole("heading", { name: "Your progress" })).toBeVisible();
});

test("public demo works without a session", async ({ page }) => {
    await page.goto("/demo");
    await expect(page.getByText("Sample game.", { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: /missed N/ })).toBeVisible();
});
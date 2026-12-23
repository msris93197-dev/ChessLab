import AxeBuilder from "@axe-core/playwright";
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

    // Practice: one exercise per concept, chosen with the picker.
    await page.goto("/practice");
    await page.getByLabel("Concept").selectOption({ label: "Forks" });
    await page.getByRole("button", { name: "Start practicing" }).click();
    await expect(page.getByText(/Exercise rating/)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Find the fork: one move that attacks two pieces.")).toBeVisible();
    await page.getByRole("button", { name: "Hint" }).click();
    await expect(page.getByText(/one move that attacks two pieces at once/)).toBeVisible();

    await page.goto("/practice");
    await page.getByLabel("Concept").selectOption({ label: "Hanging pieces" });
    await page.getByRole("button", { name: "Start practicing" }).click();
    await expect(page.getByText(/Exercise rating/)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Win the hanging piece.")).toBeVisible();
    await page.getByRole("button", { name: "Hint" }).click();
    await expect(page.getByText(/not properly protected/)).toBeVisible();

    // Progress: one separate row per concept, each with its own real-game findings.
    await page.goto("/progress");
    await expect(page.getByRole("heading", { name: "Your progress" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Forks" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Hanging pieces" })).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: "Pins" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Real-game findings" })).toHaveCount(7); // P16.14: all seven concepts
});

test("public demo works without a session", async ({ page }) => {
    await page.goto("/demo");
    await expect(page.getByText("Sample game.", { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: /missed N/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /left a piece hanging/ }).first()).toBeVisible();
});

test("import page offers Lichess and Chess.com", async ({ page }) => {
    await page.goto("/import");
    const site = page.getByLabel("Site");
    await expect(site).toHaveValue("lichess");
    await expect(page.getByLabel("Lichess username")).toBeVisible();
    await site.selectOption({ label: "Chess.com" });
    await expect(page.getByLabel("Chess.com username")).toBeVisible();
});

test("a practice exercise accepts a typed move and has no axe violations", async ({ page }) => {
    await page.goto("/practice");
    await page.getByRole("button", { name: "Start practicing" }).click();
    await expect(page).toHaveURL(/\/practice\/[0-9a-f-]{36}/); // the session page (it remounts once)
    await expect(page.getByText(/Exercise rating/)).toBeVisible({ timeout: 15_000 });
    const field = page.getByLabel("Type your move");
    await field.fill("Kz9");
    await field.press("Enter");
    await expect(page.getByRole("alert").filter({ hasText: "not a legal move" })).toBeVisible();
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
    expect(result.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
});

// Every page, as in the P14.01 accessibility check: WCAG 2.0/2.1 A and AA plus best practices.
for (const path of ["/", "/play", "/demo", "/import", "/games", "/practice", "/progress", "/methodology", "/no-such-page"]) {
    test(`no axe violations on ${path}`, async ({ page }) => {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
        expect(result.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
    });
}

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// P16.06: "Analyse all in this browser" on the Games page, with the real Stockfish worker and a mocked API.

const SHORT = "1. f4 e5 2. g4 Qh4# 0-1";

test.describe.configure({ timeout: 120_000 }); // real engine searches; CI runners are slow

type Game = { id: string; pgn: string; scored: boolean };

async function mockGames(page: Page, games: Game[], { failSave = [] as string[] } = {}) {
    const saves: string[] = [];
    await page.route("**/health/live", (route) => route.fulfill({ json: { status: "ok" } }));
    await page.route("**/v1/auth/providers", (route) => route.fulfill({ json: { github: false } }));
    await page.route("**/v1/sessions", (route) => route.fulfill({ status: 201, json: { token: "guest-token", visitor_id: "v1", expires_at: "2099-01-01T00:00:00Z" } }));
    const summary = (g: Game) => ({
        id: g.id, source: "lichess", player_color: "white", white_name: "me", black_name: "them", result: "*", ply_count: 4,
        played_at: null, created_at: "2026-12-14T00:00:00Z", analysis_state: "succeeded", moves_scored: g.scored,
    });
    await page.route("**/v1/games", (route) => route.fulfill({ json: games.map(summary) }));
    await page.route(/\/v1\/games\/[^/]+$/, (route) => {
        const game = games.find((g) => route.request().url().endsWith(`/${g.id}`))!;
        return route.fulfill({ json: { ...summary(game), pgn: game.pgn, initial_fen: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1" } });
    });
    await page.route("**/v1/games/*/move-evals?background=true", (route) => {
        const id = route.request().url().split("/v1/games/")[1].split("/")[0];
        saves.push(id);
        if (failSave.includes(id)) return route.fulfill({ status: 500, json: { error: { code: "INTERNAL", message: "Something went wrong." } } });
        return route.fulfill({ json: {} }); // the page does not read the answer
    });
    return saves;
}

test("every game without move scores is analysed one after another and saved", async ({ page }) => {
    const saves = await mockGames(page, [
        { id: "g1", pgn: SHORT, scored: false }, { id: "g2", pgn: SHORT, scored: true }, { id: "g3", pgn: SHORT, scored: false },
    ]);
    await page.goto("/games");
    await expect(page.getByText("2 games have no move scores yet.", { exact: false })).toBeVisible();
    await expect(page.getByText("Keep this tab open", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Analyse all in this browser" }).click();
    await expect(page.getByText("Done: all 2 games analysed.")).toBeVisible({ timeout: 60_000 });
    expect(saves).toEqual(["g1", "g3"]); // in list order, the scored game skipped
    await expect(page.getByRole("cell", { name: "scored" })).toHaveCount(3);
    expect(await page.evaluate(() => localStorage.getItem("chesslab.bulkAnalysis"))).toBeNull(); // nothing left to resume
});

test("a game that cannot be saved is counted and the others still run", async ({ page }) => {
    const saves = await mockGames(page, [{ id: "g1", pgn: SHORT, scored: false }, { id: "g2", pgn: SHORT, scored: false }],
        { failSave: ["g1"] });
    await page.goto("/games");
    await page.getByRole("button", { name: "Analyse all in this browser" }).click();
    await expect(page.getByText("Done: 1 of 2 games analysed. 1 game could not be loaded or saved; open it to try again."))
        .toBeVisible({ timeout: 60_000 });
    expect(saves).toEqual(["g1", "g2"]);
});

/** Holds GET /v1/games/{id} until the test calls the returned function, so a reload or Cancel always lands mid-game. */
async function hold(page: Page, id: string): Promise<() => void> {
    let release = () => { };
    const released = new Promise<void>((resolve) => { release = resolve; });
    await page.route(`**/v1/games/${id}`, async (route) => {
        await released;
        await route.fallback(); // then answer as mockGames does
    });
    return release;
}

test("a run cancelled or interrupted by a reload continues where it stopped", async ({ page }) => {
    const saves = await mockGames(page, [{ id: "g1", pgn: SHORT, scored: false }, { id: "g2", pgn: SHORT, scored: false }]);
    const releaseG1 = await hold(page, "g1");
    const releaseG2 = await hold(page, "g2");
    await page.goto("/games");
    await page.getByRole("button", { name: "Analyse all in this browser" }).click();
    await expect(page.getByRole("progressbar", { name: "Games analysed" })).toHaveAttribute("aria-valuemax", "2");
    await expect(page.getByText("Analysing game 1 of 2…")).toBeVisible();

    await page.reload(); // like closing the tab half-way through game 1
    await expect(page.getByText("Stopped after 0 of 2 games; 2 left.")).toBeVisible();
    expect(saves).toEqual([]);

    const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
    expect(axe.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);

    releaseG1();
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByText("Analysing game 2 of 2…")).toBeVisible({ timeout: 60_000 }); // game 1 saved, game 2 held
    await expect(page.getByRole("progressbar", { name: "Games analysed" })).toHaveAttribute("aria-valuenow", "1");
    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByText("Stopped after 1 of 2 games; 1 left.")).toBeVisible();
    expect(saves).toEqual(["g1"]);

    releaseG2();
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByText("Done: all 2 games analysed.")).toBeVisible({ timeout: 60_000 });
    expect(saves).toEqual(["g1", "g2"]);
});

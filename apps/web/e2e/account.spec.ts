import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// P15.13: optional GitHub sign-in. The API is mocked here (GitHub cannot be driven from a test), so this runs
// without a backend; the server side (state, ownership, moving rows) is covered by services/backend/tests/test_accounts.py.

async function mockApi(page: Page, { github }: { github: boolean }) {
    const calls: { path: string; auth: string | null; body: unknown }[] = [];
    await page.route("**/health/live", (route) => route.fulfill({ json: { status: "ok" } }));
    await page.route("**/v1/auth/providers", (route) => route.fulfill({ json: { github } }));
    await page.route("**/v1/sessions", (route) => route.fulfill({ status: 201, json: { token: "guest-token", visitor_id: "v1", expires_at: "2099-01-01T00:00:00Z" } }));
    await page.route("**/v1/auth/**", async (route) => {
        const req = route.request();
        const path = new URL(req.url()).pathname;
        calls.push({ path, auth: req.headers()["authorization"] ?? null, body: req.postDataJSON() });
        if (path.endsWith("/github/start")) {
            // Stand-in for GitHub: send the browser straight back to the callback with a code and the state.
            const origin = new URL(page.url()).origin;
            return route.fulfill({ json: { authorize_url: `${origin}/auth/callback?code=the-code&state=the-state-0123456789` } });
        }
        if (path.endsWith("/github/complete")) {
            return route.fulfill({ json: { token: "account-token", login: "alice",
                moved: { games: 2, imports: 1, practice_sessions: 3, ratings: 1 } } });
        }
        if (path.endsWith("/sign-out")) return route.fulfill({ status: 204 });
        return route.fallback();
    });
    return calls;
}

test("no sign-in button when the server has sign-in turned off", async ({ page }) => {
    await mockApi(page, { github: false });
    await page.goto("/play");
    await expect(page.getByTestId("server-status")).toHaveText("Server ready");
    await expect(page.getByRole("button", { name: "Sign in with GitHub" })).toHaveCount(0);
    await expect(page.getByText("Your data is tied to this browser.", { exact: false })).toBeVisible();
});

test("signing in moves the guest's data, then signing out returns to a guest", async ({ page }) => {
    const calls = await mockApi(page, { github: true });
    await page.goto("/play");
    await page.getByRole("button", { name: "Sign in with GitHub" }).click();

    await expect(page.getByText("Signed in as alice.")).toBeVisible();
    await expect(page.getByText("2 games, 3 practice sessions and 1 rating")).toBeVisible();
    const complete = calls.find((c) => c.path.endsWith("/github/complete"))!;
    expect(complete.auth).toBe("Bearer guest-token"); // proves it is this guest's data being claimed
    expect(complete.body).toEqual({ code: "the-code", state: "the-state-0123456789" });
    expect(await page.evaluate(() => localStorage.getItem("chesslab.guestToken"))).toBe("account-token");

    await page.getByRole("link", { name: "Continue" }).click();
    await expect(page).toHaveURL(/\/play$/); // back where sign-in started
    await expect(page.getByRole("banner").getByText("alice")).toBeVisible();
    await expect(page.getByText("Signed in as alice: your data follows your GitHub account")).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).click();
    // Sign-out clears the account first (the button flips at once) and then loads "/":
    // wait for that page to finish loading before reading its storage.
    await page.waitForURL((url) => url.pathname === "/");
    await expect(page.getByRole("button", { name: "Sign in with GitHub" })).toBeVisible();
    expect(calls.find((c) => c.path.endsWith("/sign-out"))!.auth).toBe("Bearer account-token");
    expect(await page.evaluate(() => [localStorage.getItem("chesslab.guestToken"), localStorage.getItem("chesslab.account")]))
        .toEqual([null, null]);
});

test("cancelling on GitHub keeps you a guest", async ({ page }) => {
    await mockApi(page, { github: true });
    await page.goto("/auth/callback?error=access_denied&state=x");
    await expect(page.getByText("Sign-in was cancelled on GitHub.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Sign in with GitHub" })).toBeVisible();
});

test("the sign-in pages have no axe violations", async ({ page }) => {
    await mockApi(page, { github: true });
    await page.goto("/auth/callback?code=the-code&state=the-state-0123456789");
    await expect(page.getByText("Signed in as alice.")).toBeVisible();
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
    expect(result.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
});

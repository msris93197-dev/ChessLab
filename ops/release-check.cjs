// Release check (P14.09; P16.17 adds full analysis, a blunder, a real-game fork and a pin): the "Deployment verification" journeys, run against a deployed site in a fresh
// browser profile (like an incognito window). Run from apps/web so Playwright resolves:
//   cd apps/web && node ../../ops/release-check.cjs https://chess-lab-lilac.vercel.app https://chesslab-6kf0.onrender.com
// It creates throwaway guest data (deleted automatically after 30 days) and imports 3 games each from the public Lichess bot
// "maia1" and the public Chess.com account "hikaru".
const { chromium } = require(require.resolve("playwright", { paths: [process.cwd()] }));

const SITE = (process.argv[2] || "http://localhost:5180").replace(/\/$/, "");
const API = (process.argv[3] || "http://localhost:8010").replace(/\/$/, "");
const results = [];
const check = (name, ok, detail = "") => {
  results.push(ok);
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? `  [${detail}]` : ""}`);
};
// P15.16: White's 2. Bg5 leaves the bishop to Qxg5; the detector reports it as a hanging piece.
const HANGING_PGN = '[Event "release check hanging"]\n[White "me"]\n[Black "Stockfish"]\n[Result "0-1"]\n\n1. d4 e5 2. Bg5 Qxg5 3. Nf3 Qe7 0-1\n';
// P16.17: a real Lichess game (lichess.org/dTif4lPB, labelled FK-151 in P16.08), cut after move 11. Black's 10... Nxf3+
// misses the knight fork 10... Nc2+ (king on e1 and rook on a1); the whole-game scan reported it in 5 of 5 local runs.
// (Queen forks are switched off since P16.08, so the original queen-fork game no longer applies.)
const FORK_PGN = '[Event "release check fork"]\n[White "opponent"]\n[Black "me"]\n[Result "*"]\n\n1. e4 c5 2. Nf3 e6 3. c3 d5 4. e5 Nc6 5. d4 Qb6 6. b3 cxd4 7. cxd4 Bb4+ 8. Bd2 Nxd4 9. Bxb4 Qxb4+ 10. Qd2 Nxf3+ 11. gxf3 *\n';
const GOOD_PGN = '[Event "release check"]\n[White "me"]\n[Black "Stockfish"]\n[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n';

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 850 } });
  const page = await ctx.newPage();
  const consoleErrors = [];
  // P16.17: a new game has no move scores yet, so GET /v1/games/<id>/move-evals answers 404 on purpose (the review then
  // scores the moves); the browser logs that as "Failed to load resource". Only that expected 404 is ignored.
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    const url = (m.location() && m.location().url) || "";
    if (/\/move-evals$/.test(url) && /status of 404/.test(m.text())) return;
    consoleErrors.push(`${m.text()} ${url}`.trim());
  });
  page.on("pageerror", (e) => consoleErrors.push(e.message));
  const apiCall = (path, init) =>
    page.evaluate(async ({ api, path, init }) => {
      const token = localStorage.getItem("chesslab.guestToken");
      const headers = { Authorization: `Bearer ${token}`, ...(init && init.json ? { "Content-Type": "application/json" } : {}) };
      const r = await fetch(api + path, { method: (init && init.method) || "GET", headers, body: init && init.json ? JSON.stringify(init.json) : undefined });
      return { status: r.status, body: await r.json().catch(() => null) };
    }, { api: API, path, init });

  // 1. Wake the API (free plan) and open the site.
  const t0 = Date.now();
  const health = await (await fetch(`${API}/health/ready`)).json().catch(() => ({}));
  check("API ready", health.status === "ready", `${Math.round((Date.now() - t0) / 1000)} s`);
  await page.goto(SITE + "/");
  check("home loads", await page.getByRole("heading", { name: "ChessLab" }).isVisible());

  // 2. Choose Black and receive a legal engine opening move.
  await page.goto(SITE + "/play");
  await page.getByLabel("Black").check();
  await page.getByRole("button", { name: "Start game" }).click();
  const moves = page.getByRole("table", { name: "Moves" }).getByRole("button");
  await moves.first().waitFor({ timeout: 30000 });
  check("Black: engine plays a legal first move", (await moves.count()) === 1, await moves.first().innerText());

  // 2b. (P15.16) A keyboard-only move: type it, press Enter, the engine replies. e6 is legal after any first move.
  const field = page.getByLabel("Type your move");
  await field.focus();
  await page.keyboard.type("e6");
  await page.keyboard.press("Enter");
  const typed = await moves.nth(2).waitFor({ timeout: 30000 }).then(() => true, () => false);
  check("keyboard-only move played, engine replied", typed && (await moves.nth(1).innerText()) === "e6", `${await moves.count()} moves`);

  // 2c. (P15.16) The unfinished game survives a refresh.
  const before = await moves.allInnerTexts();
  await page.reload();
  await page.getByRole("button", { name: "Resume game" }).click({ timeout: 30000 });
  await moves.nth(before.length - 1).waitFor({ timeout: 30000 });
  check("unfinished game resumes after a refresh", JSON.stringify(await moves.allInnerTexts()) === JSON.stringify(before), before.join(" "));

  // 3. Finish (resign) a game, review it, launch practice.
  await page.getByRole("button", { name: "Resign" }).click();
  await page.getByRole("button", { name: "Review game" }).click();
  await page.getByRole("link", { name: "Open review →" }).click();
  const reviewUrl = page.url();
  await page.getByText(/Analysed \d+ of \d+ of your moves/).waitFor({ timeout: 120000 });
  check("resign -> review -> analysis finished", true, reviewUrl.replace(SITE, ""));
  await page.reload();
  check("deep link /review/<id> survives a reload", await page.getByText(/Analysed \d+ of \d+ of your moves/).waitFor({ timeout: 30000 }).then(() => true, () => false));

  // 3b. (P15.16) A review that finds a hanging piece (pipeline forks-hanging-v1).
  const hanging = await apiCall("/v1/games", { method: "POST", json: { pgn: HANGING_PGN, player_color: "white" } });
  if (hanging.body && hanging.body.game_id) await page.goto(`${SITE}/review/${hanging.body.game_id}`);
  check("review shows a hanging-piece finding",
    await page.getByRole("button", { name: /left a piece hanging to Qxg5/ }).waitFor({ timeout: 120000 }).then(() => true, () => false),
    hanging.body && hanging.body.game_id ? `/review/${hanging.body.game_id}` : `save failed: ${hanging.status}`);

  // 3c. (P16.17) Full analysis: the browser scores every move and saves the scores; the blunder 2. Bg5 shows the best
  // move, and the server's mistake check names its tactic (the review polls until it is checked).
  const saved = await page.getByText("Scores saved with this game.", { exact: false }).waitFor({ timeout: 180000 }).then(() => true, () => false);
  check("full analysis: every move scored in the browser and saved", saved && (await page.getByTestId("accuracy").isVisible()));
  const bg5 = page.getByRole("table", { name: "Moves" }).getByRole("button", { name: "Bg5 (blunder)" });
  const marked = await bg5.waitFor({ timeout: 30000 }).then(() => true, () => false);
  if (marked) await bg5.click();
  const details = marked ? await page.getByTestId("move-details").innerText() : "";
  check("a blunder is marked with the best move", /Best was \S+/.test(details), marked ? (details.match(/Best was [^.]*/) || [""])[0] : "Bg5 not marked as a blunder");
  const named = await page.getByTestId("mistake-tactic").filter({ hasText: "Tactic: Hanging piece" }).waitFor({ timeout: 120000 }).then(() => true, () => false);
  check("the server names the blunder's tactic", named, named ? "Hanging piece" : await page.getByTestId("mistake-tactic").innerText().catch(() => "no tactic line"));

  // 3d. (P16.17) A missed fork in a real game, found by the whole-game scan.
  const fork = await apiCall("/v1/games", { method: "POST", json: { pgn: FORK_PGN, player_color: "black" } });
  if (fork.body && fork.body.game_id) await page.goto(`${SITE}/review/${fork.body.game_id}`);
  check("review shows a missed fork from a real game",
    await page.getByRole("button", { name: /missed Nc2\+/ }).waitFor({ timeout: 120000 }).then(() => true, () => false),
    fork.body && fork.body.game_id ? `/review/${fork.body.game_id}` : `save failed: ${fork.status}`);

  // 4. Practice attempt; progress persists after refresh.
  await page.goto(SITE + "/practice");
  await page.getByLabel("Concept").selectOption("fork", { timeout: 60000 });
  await page.getByRole("button", { name: "Start practicing" }).click();
  await page.getByText(/Exercise rating/).waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "Show solution" }).click();
  await page.getByText("Here is the final position of the solution.").waitFor();
  await page.reload();
  check("deep link /practice/<id> survives a reload", await page.getByText(/Exercise rating/).waitFor({ timeout: 30000 }).then(() => true, () => false));
  await page.goto(SITE + "/progress");
  await page.getByRole("heading", { name: "Your progress" }).waitFor({ timeout: 30000 });
  await page.reload();
  await page.getByRole("heading", { name: "Your progress" }).waitFor({ timeout: 30000 });
  const progress = await apiCall("/v1/progress");
  const kf = progress.body && progress.body.concepts.find((c) => c.concept === "fork");
  check("practice attempt recorded and persists after refresh", kf && kf.practice.attempts === 1, kf ? `attempts ${kf.practice.attempts}, rating ${Math.round(kf.rating)}` : "");

  // 4b. (P16.17) Practice one of the new concepts (P16.14): a pin.
  await page.goto(SITE + "/practice");
  await page.getByLabel("Concept").selectOption("pin", { timeout: 60000 });
  await page.getByRole("button", { name: "Start practicing" }).click();
  await page.getByText(/Exercise rating/).waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "Show solution" }).click();
  await page.getByText("Here is the final position of the solution.").waitFor();
  const afterPin = await apiCall("/v1/progress");
  const pin = afterPin.body && afterPin.body.concepts.find((c) => c.concept === "pin");
  check("practice a new concept (pin) and see it on Progress", pin && pin.practice.attempts === 1, pin ? `attempts ${pin.practice.attempts}` : "no pin row");

  // 5. Import a real Lichess user (re-import must not duplicate games), then a real Chess.com user.
  const runImport = async (provider = "lichess", username = "maia1") => {
    const start = await apiCall("/v1/imports", { method: "POST", json: { provider, username, max_games: 3 } });
    if (start.status !== 202) return { start };
    let run = start.body;
    for (let i = 0; i < 90 && !["succeeded", "failed", "cancelled"].includes(run.state); i++) {
      await page.waitForTimeout(2000);
      run = (await apiCall(`/v1/imports/${start.body.id}`)).body;
    }
    return { start, run };
  };
  // P16.17: maia1 plays all the time, so a new game can finish between the two imports. Count duplicates (the same
  // site, start time and players twice), not games.
  const dupes = (games) => {
    const imported = games.filter((g) => g.source === "lichess" || g.source === "chesscom");
    return imported.length - new Set(imported.map((g) => `${g.source} ${g.played_at} ${g.white_name} ${g.black_name}`)).size;
  };
  const first = await runImport();
  const gamesAfterFirst = (await apiCall("/v1/games")).body.length;
  const second = await runImport();
  const listAfterSecond = (await apiCall("/v1/games")).body;
  const gamesAfterSecond = listAfterSecond.length;
  check("Lichess import finishes", first.run && first.run.state === "succeeded", first.run ? `fetched ${first.run.fetched}` : JSON.stringify(first.start));
  check("re-import does not duplicate games", dupes(listAfterSecond) === 0,
    `${gamesAfterFirst} -> ${gamesAfterSecond} games, ${dupes(listAfterSecond)} duplicates`);
  const chesscom = await runImport("chesscom", "hikaru");
  const gamesAfterChesscom = (await apiCall("/v1/games")).body.length;
  check("Chess.com import finishes", chesscom.run && chesscom.run.state === "succeeded" && gamesAfterChesscom > gamesAfterSecond,
    chesscom.run ? `fetched ${chesscom.run.fetched}, ${gamesAfterSecond} -> ${gamesAfterChesscom} games` : JSON.stringify(chesscom.start));

  // 6. Cancel a batch.
  const big = await apiCall("/v1/imports", { method: "POST", json: { provider: "lichess", username: "maia5", max_games: 200 } });
  const cancel = big.body && big.body.job_id ? await apiCall(`/v1/jobs/${big.body.job_id}/cancel`, { method: "POST" }) : { status: 0 };
  let cancelled = null;
  for (let i = 0; i < 30; i++) {
    await page.waitForTimeout(2000);
    cancelled = (await apiCall(`/v1/imports/${big.body.id}`)).body;
    if (["cancelled", "succeeded", "failed"].includes(cancelled.state)) break;
  }
  check("cancel an import stops it", cancel.status < 300 && cancelled && cancelled.state === "cancelled", cancelled ? `state ${cancelled.state}, fetched ${cancelled.fetched}` : "");

  // 7. Upload valid and invalid PGN files: safe per-game errors.
  await page.goto(SITE + "/import");
  const upload = async (name, text) => {
    await page.locator('input[type="file"]').setInputFiles({ name, mimeType: "text/plain", buffer: Buffer.from(text) });
    await page.getByLabel("Or your colour").selectOption("white");
    await page.getByRole("button", { name: "Upload" }).click();
    const msg = page.locator("p[aria-live=polite]");
    await msg.waitFor({ timeout: 30000 });
    const t = await msg.innerText();
    await page.reload();
    return t;
  };
  const ok = await upload("good.pgn", GOOD_PGN.replace("release check", `release check ${Date.now()}`));
  check("valid PGN upload accepted", /1 games accepted/.test(ok), ok);
  const bad = await upload("bad.pgn", '[Event "bad"]\n\n1. e4 e5 2. Ke3 Kd6 *\n');
  check("invalid PGN rejected with a per-game error", /0 games accepted.*1 rejected/.test(bad), bad.slice(0, 90));

  // 8. Deep links and the public demo in a second, empty browser profile.
  const fresh = await browser.newContext();
  const p2 = await fresh.newPage();
  for (const path of ["/methodology", "/demo", "/games"]) {
    const r = await p2.goto(SITE + path);
    check(`deep link ${path} loads (no 404)`, r.status() === 200 && !(await p2.getByText("Page not found").isVisible()));
  }
  await p2.goto(SITE + "/demo");
  check("public demo shows a finding", await p2.getByRole("button", { name: /missed N/ }).waitFor({ timeout: 30000 }).then(() => true, () => false));
  await fresh.close();

  // 9. Console and network clean: no CORS errors, mixed content or failed assets.
  const bad2 = consoleErrors.filter((e) => /CORS|Mixed Content|Failed to load resource|Refused/i.test(e));
  check("console clean (no CORS, mixed content, missing assets, CSP)", bad2.length === 0, bad2.slice(0, 2).join(" | ") || `${consoleErrors.length} other console errors`);

  await browser.close();
  console.log(`\n${results.filter(Boolean).length}/${results.length} passed`);
  process.exit(results.every(Boolean) ? 0 : 1);
})();

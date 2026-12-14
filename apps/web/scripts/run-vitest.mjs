// P15.15: run Vitest from the folder's real spelling.
//
// On Windows the same folder can be opened as D:\... or d:\... (VS Code and Antigravity terminals use
// lower case). Vitest normalises its root to upper case, but npx loads Vitest itself from the
// lower-case path, so each test worker ends up with two copies of the runner and every file fails with
// "TypeError: Cannot read properties of undefined (reading 'config')" and "Tests no tests".
// realpathSync.native gives the real spelling; starting Vitest from there removes the mismatch.
// On Linux and macOS this is a plain `vitest run`.
import { spawnSync } from "node:child_process";
import { realpathSync } from "node:fs";
import { join } from "node:path";

const cwd = realpathSync.native(process.cwd());
const vitest = join(cwd, "node_modules", "vitest", "vitest.mjs");
const result = spawnSync(process.execPath, [vitest, "run", ...process.argv.slice(2)], { cwd, stdio: "inherit" });
process.exit(result.status ?? 1);

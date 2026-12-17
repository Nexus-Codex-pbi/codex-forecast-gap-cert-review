import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync, readFileSync } from "node:fs";
import { randomUUID } from "node:crypto";
const sibling = "../pbiTimeBreakdown";
const manifest = JSON.parse(readFileSync("pbiviz.json"));
if (manifest.visual.guid !== "REPLACE_THIS_GUID_BEFORE_BUILDING") throw Error("GUID already generated; bootstrap is one-time only");
function source(file) { return execFileSync("git", ["-C", sibling, "show", `feat/abc-classification:${file}`]); }
for (const file of ["package.json", "package-lock.json", "tsconfig.json", "eslint.config.mjs", "assets/icon.png", "tests/build.cjs", "tests/source-loader.cjs", "tests/style-loader.cjs", "tests/host.js"]) {
    mkdirSync(file.split("/").slice(0, -1).join("/") || ".", { recursive: true });
    writeFileSync(file, source(file));
}
const p = JSON.parse(readFileSync("package.json"));
p.name = "pbi-forecast-gap"; p.version = "1.0.0";
p.scripts = { ...p.scripts, "test:model": "node tests/model-tests.cjs", "test:browser": "python3 -B tests/browser.py" };
writeFileSync("package.json", JSON.stringify(p, null, 2) + "\n");
const lock = JSON.parse(readFileSync("package-lock.json"));
lock.name = p.name; lock.version = p.version;
lock.packages[""].name = p.name; lock.packages[""].version = p.version;
writeFileSync("package-lock.json", JSON.stringify(lock, null, 2) + "\n");
Object.assign(manifest.visual, {
    name: "codexForecastGap", displayName: "Codex Forecast Gap",
    guid: "codexForecastGap" + randomUUID().replaceAll("-", ""),
    description: "Compare forecast and actual by period, with gap, mean absolute percentage error and aggregate forecast bias."
});
writeFileSync("pbiviz.json", JSON.stringify(manifest, null, 2) + "\n");
console.log(manifest.visual.guid);

// Card #1184, G1: the grouped format layout keeps every saved setting.
//
//   node tests/pane-layout.cjs
//
// Loads the production src/settings.ts and the 1.0.0.1 settings.ts (git archive of BASE, read-only, into a temp dir),
// builds both formatting models with the visual's own powerbi-visuals-utils-formattingmodel, and checks:
//   P1  the top level is exactly Appearance (Theme first), Chart settings, Licence, with the named groups;
//   P2  every (objectName, propertyName) pair the 1.0.0.1 pane wrote is still written, and every pair the new pane writes
//       is in capabilities.json (additions are allowed, a rename or a removal fails);
//   P3  every revert-to-default descriptor names a 1.0.0.1 pair or a capabilities pair, never a composite card's name;
//   P4  two full synthetic saved-object sets (every capabilities property set, two different values each) read back
//       through the new model exactly as through the 1.0.0.1 model, pair by pair;
//   P5  the sample .pbix's saved objects (CodexForecastGap_Sample.pbix, SAMPLE-HINTS 2026-12-01) read back the same;
//   P6  the library resolves an UNPINNED slice in a composite group against the composite card's name (the reason
//       paneLayout.pinObject exists): if this ever stops being true the pin is dead weight and this check says so.
// An assertion failure prints FAIL and exits 1; any other exception prints ERROR and exits 2.
const fs = require("fs"), path = require("path"), vm = require("vm"), os = require("os");
const { execFileSync } = require("child_process");
const ts = require("typescript");

const ROOT = path.resolve(__dirname, "..");
const BASE = "d032d8a"; // fix/format-parity-2026-12-03 head, version 1.0.0.1: the pane a saved report was written by
const LIB = path.join(ROOT, "node_modules/powerbi-visuals-utils-formattingmodel/lib");
const SAMPLE = path.join(__dirname, "fixtures/sample-1.0.0.1-objects.json");

class AssertionFailure extends Error {}
const assert = (c, m) => { if (!c) throw new AssertionFailure(typeof m === "function" ? m() : m); };

// powerbi-visuals-api has no runtime enums (const enums inline at package time); the slices only carry these values.
const enums = { ValidatorType: { Min: 0, Max: 1 }, VisualEnumerationInstanceKinds: { Constant: 1, Rule: 2, ConstantOrRule: 3 } };
const api = new Proxy({}, { get: (_, k) => k === "__esModule" ? true : k === "default" ? api : k === "visuals" ? api : enums[k] ?? new Proxy({}, { get: () => 0 }) });

function loader() {
    const cache = new Map();
    const load = file => {
        if (cache.has(file)) return cache.get(file).exports;
        if (file.endsWith(".json")) return JSON.parse(fs.readFileSync(file, "utf8"));
        const code = ts.transpileModule(fs.readFileSync(file, "utf8"), { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, esModuleInterop: true } }).outputText;
        const module = { exports: {} }; cache.set(file, module);
        const req = spec => {
            if (spec === "powerbi-visuals-api") return api;
            if (spec.startsWith("powerbi-visuals-utils-")) {
                // ESM packages: transpiled like the sources, so one instance serves every importer.
                const pkg = path.join(ROOT, "node_modules", spec), main = JSON.parse(fs.readFileSync(path.join(pkg, "package.json"), "utf8")).main || "index.js";
                const m = path.join(pkg, main);
                return load(fs.existsSync(m) ? m : m + ".js");
            }
            if (spec.startsWith(".")) {
                const base = path.resolve(path.dirname(file), spec);
                for (const f of [base, base + ".ts", base + ".js", path.join(base, "index.js"), path.join(base, "index.ts")]) if (fs.existsSync(f) && fs.statSync(f).isFile()) return load(f);
            }
            return require(spec);
        };
        vm.runInContext(code, vm.createContext({ module, exports: module.exports, require: req, console, Math, Number, String, Array, Object, JSON, Map, Set, RegExp, Date, Symbol }));
        return module.exports;
    };
    return load;
}
// One library instance serves both models (as one bundle would), so instanceof checks hold across them.
const load = loader();
const { formattingSettings: F } = load(path.join(LIB, "index.js"));

let baseDir;
function baseSettings() {
    baseDir = fs.mkdtempSync(path.join(os.tmpdir(), "fg-pane-base-"));
    const tar = execFileSync("git", ["-C", ROOT, "archive", BASE, "src"]);
    execFileSync("tar", ["-x", "-C", baseDir], { input: tar });
    return load(path.join(baseDir, "src/settings.ts")).Settings;
}
const NewSettings = load(path.join(ROOT, "src/settings.ts")).Settings;
// The visual's own service (visual.ts): the library's, with the composite-card revert list keyed by pair.
const { PaneFormattingService: FormattingSettingsService } = load(path.join(ROOT, "src/paneLayout.ts"));
const OldSettings = baseSettings();
const loc = { getDisplayName: k => k };
const service = new FormattingSettingsService(loc);
const caps = JSON.parse(fs.readFileSync(path.join(ROOT, "capabilities.json"), "utf8"));
const capPairs = new Set(Object.entries(caps.objects).flatMap(([o, v]) => Object.keys(v.properties || {}).map(p => `${o}.${p}`)));

/** Every descriptor in a built formatting model, with the value the pane shows for it. */
function walk(model) {
    const pairs = new Map(), reverts = [];
    const visit = (node, inRevert) => {
        if (!node || typeof node !== "object") return;
        if (Array.isArray(node)) { node.forEach(n => visit(n, inRevert)); return; }
        if (node.descriptor && node.descriptor.objectName) {
            const k = `${node.descriptor.objectName}.${node.descriptor.propertyName}`;
            if (!pairs.has(k)) pairs.set(k, JSON.stringify(node.value));
        }
        for (const [key, v] of Object.entries(node)) {
            if (key === "revertToDefaultDescriptors") { for (const d of v || []) reverts.push(`${d.objectName}.${d.propertyName}`); continue; }
            if (key !== "descriptor") visit(v, inRevert);
        }
    };
    visit(model, false);
    return { pairs, reverts };
}
const build = (Settings, objects) => {
    const s = objects ? service.populateFormattingSettingsModel(Settings, { metadata: { objects } }) : new Settings();
    s.codexTheme?.reveal?.(); // the visual reveals mode-dependent slices on every update; do the same for both models
    return { settings: s, ...walk(service.buildFormattingModel(s)) };
};

/** A saved-object set with EVERY capabilities property set; `flip` picks the second value of each kind. */
function synthetic(flip) {
    const out = {};
    for (const [o, def] of Object.entries(caps.objects)) {
        for (const [p, prop] of Object.entries(def.properties || {})) {
            const t = prop.type || {};
            let v;
            if (t.bool) v = !flip;
            else if (t.numeric || t.integer) v = flip ? 3 : 7;
            else if (t.fill) v = { solid: { color: flip ? "#123456" : "#ABCDEF" } };
            else if (t.enumeration) { const e = t.enumeration; v = e[flip ? e.length - 1 : Math.min(1, e.length - 1)].value; }
            else if (t.formatting && t.formatting.fontFamily) v = flip ? "Georgia" : "Courier New";
            else if (t.formatting && t.formatting.fontSize) v = flip ? 11 : 19;
            else if (t.formatting && t.formatting.alignment) v = flip ? "right" : "center";
            else if (t.text) v = flip ? "saved text B" : "saved text A";
            else continue;
            (out[o] = out[o] || {})[p] = v;
        }
    }
    // Neon on and a forced mode reveal every Codex Theme slice, so their saved values are shown by both panes. (A saved
    // mode "neon" is the retired value: reveal() migrates it to Dark + Neon, in both panes.)
    out.codexTheme.mode = flip ? "light" : "dark"; out.codexTheme.neon = true;
    return out;
}

const checks = [];
const check = (name, fn) => checks.push({ name, fn });

check("P1-top-level-cards", () => {
    const m = service.buildFormattingModel(new NewSettings());
    const cards = m.cards.map(c => c.uid);
    assert(JSON.stringify(cards) === JSON.stringify(["appearance-card", "chartSettings-card", "licence-card"]), () => `cards ${JSON.stringify(cards)}`);
    const groups = Object.fromEntries(m.cards.map(c => [c.uid, (c.groups || []).map(g => g.displayName)]));
    assert(JSON.stringify(groups["appearance-card"]) === JSON.stringify(["appearanceTheme", "titleSettings", "background", "visualBorder", "cardSignature", "appearancePadding"]), () => `appearance ${JSON.stringify(groups["appearance-card"])}`);
    assert(groups["chartSettings-card"][0] === "comparison", () => `chart ${JSON.stringify(groups["chartSettings-card"])}`);
    const licence = m.cards[2].groups.flatMap(g => g.slices.map(sl => `${sl.control.properties.descriptor.objectName}.${sl.control.properties.descriptor.propertyName}`));
    assert(JSON.stringify(licence) === JSON.stringify(["licence.key"]), () => `licence ${JSON.stringify(licence)}`);
    const uids = []; JSON.stringify(m, (k, v) => { if (k === "uid") uids.push(v); return v; });
    assert(new Set(uids).size === uids.length, () => `duplicate uids ${uids.filter((u, i) => uids.indexOf(u) !== i)}`);
    console.log(`  cards ${cards.join(", ")}; ${uids.length} uids, all unique`);
});
check("P2-pairs-kept-additions-only", () => {
    for (const objects of [null, synthetic(false), synthetic(true)]) {
        const old = build(OldSettings, objects), now = build(NewSettings, objects);
        const lost = [...old.pairs.keys()].filter(k => !now.pairs.has(k));
        assert(!lost.length, () => `pairs lost or renamed: ${lost.join(", ")}`);
        const unknown = [...now.pairs.keys()].filter(k => !capPairs.has(k));
        assert(!unknown.length, () => `pairs not in capabilities.json: ${unknown.join(", ")}`);
    }
    const old = build(OldSettings, synthetic(false)), now = build(NewSettings, synthetic(false));
    const added = [...now.pairs.keys()].filter(k => !old.pairs.has(k));
    console.log(`  1.0.0.1 pane pairs ${old.pairs.size}; new pane pairs ${now.pairs.size}; added ${added.length}${added.length ? ": " + added.join(", ") : ""}`);
});
check("P3-revert-descriptors-on-saved-objects", () => {
    const old = build(OldSettings, synthetic(false)), now = build(NewSettings, synthetic(false));
    const bad = now.reverts.filter(k => !capPairs.has(k));
    assert(!bad.length, () => `revert descriptors off capabilities: ${bad.join(", ")}`);
    const lost = old.reverts.filter(k => !now.reverts.includes(k));
    assert(!lost.length, () => `revert descriptors lost: ${lost.join(", ")}`);
    console.log(`  revert descriptors: 1.0.0.1 ${old.reverts.length}, new ${now.reverts.length}`);
});
check("P4-every-saved-value-reads-back", () => {
    let compared = 0, savedAll = 0;
    for (const flip of [false, true]) {
        const objects = synthetic(flip), old = build(OldSettings, objects), now = build(NewSettings, objects);
        for (const [k, v] of old.pairs) {
            assert(now.pairs.get(k) === v, () => `${k}: 1.0.0.1 reads ${v}, new reads ${now.pairs.get(k)}`);
            compared++;
        }
        // And the value really is the saved one, not a default both happen to share.
        let saved = 0;
        for (const [k, v] of now.pairs) {
            const [o, p] = k.split(".");
            if (!(objects[o] && p in objects[o])) continue;
            const want = objects[o][p], got = JSON.parse(v);
            const same = JSON.stringify(got) === JSON.stringify(want) || (want && want.solid && got && got.value === want.solid.color) || (got && typeof got === "object" && (got.value === want || JSON.stringify(got.value) === JSON.stringify(want)));
            assert(same, () => `${k}: saved ${JSON.stringify(want)}, pane shows ${v}`);
            saved++;
        }
        assert(saved >= old.pairs.size, () => `only ${saved} saved values checked`);
        savedAll += saved;
    }
    console.log(`  ${compared} pair values identical across two full saved sets; ${savedAll} saved values (every pane pair, both sets) read back as saved`);
});
check("P5-sample-pbix-objects-read-back", () => {
    const sample = JSON.parse(fs.readFileSync(SAMPLE, "utf8"));
    let n = 0;
    for (const v of sample.visuals) {
        const old = build(OldSettings, v.objects), now = build(NewSettings, v.objects);
        for (const [o, props] of Object.entries(v.objects)) for (const [p, want] of Object.entries(props)) {
            const k = `${o}.${p}`;
            assert(old.pairs.get(k) === now.pairs.get(k), () => `${v.page} ${k}: 1.0.0.1 ${old.pairs.get(k)}, new ${now.pairs.get(k)}`);
            const got = JSON.parse(now.pairs.get(k));
            assert((got && got.value) === want || got === want, () => `${v.page} ${k}: saved ${want}, new pane ${now.pairs.get(k)}`);
            n++;
        }
        assert(now.settings.comparison.style.value.value === (v.objects.comparison?.style ?? "lines"), `${v.page}: style`);
    }
    console.log(`  ${sample.visuals.length} sample visuals, ${n} saved values read back (sha256 ${sample.sha256.slice(0, 12)})`);
});
check("P6-unpinned-slice-takes-the-composite-name", () => {
    const toggle = new F.ToggleSwitch({ name: "showTitle", displayName: "x", value: false });
    class Probe extends F.CompositeCard { name = "appearance"; groups = [new F.Group({ name: "g", displayName: "g", slices: [toggle] })]; }
    class M extends F.Model { probe = new Probe(); cards = [this.probe]; }
    const s = service.populateFormattingSettingsModel(M, { metadata: { objects: { titleSettings: { showTitle: true }, appearance: { showTitle: true } } } });
    const d = walk(service.buildFormattingModel(s)).pairs;
    assert(d.has("appearance.showTitle") && !d.has("titleSettings.showTitle"), () => `library resolved ${[...d.keys()]}`);
});

let failed = 0, errors = 0;
for (const { name, fn } of checks) {
    try { fn(); console.log(`PASS ${name}`); }
    catch (e) { if (e instanceof AssertionFailure) { failed++; console.log(`FAIL ${name}: ${e.message}`); } else { errors++; console.log(`ERROR ${name}: ${String(e && e.stack || e).split("\n").slice(0, 4).join(" | ")}`); } }
}
if (baseDir) fs.rmSync(baseDir, { recursive: true, force: true });
console.log(`PANE LAYOUT ${checks.length - failed - errors}/${checks.length} checks passed; ${errors} harness errors`);
process.exit(errors ? 2 : failed ? 1 : 0);

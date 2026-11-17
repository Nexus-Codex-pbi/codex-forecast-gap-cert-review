// Fix round 2 unit checks on production source (transpiled in memory, nothing written).
// Pins the label placer's 1 px tolerance, the two-digit year, the 1e15 exponent threshold, and fuzzes
// percentFn near its floors to show that no "-0%" / "+0%" can be produced (the reason the old
// minus-zero strip was removed as unreachable).   Usage: node tests/fix2-unit.cjs
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const ts = require("typescript");
const SRC = path.resolve(__dirname, "../src");
const cache = new Map();
function load(file, extra = "", globals = {}) {
    const key = file + extra;
    if (cache.has(key)) return cache.get(key);
    const text = fs.readFileSync(file, "utf8") + extra;
    const code = ts.transpileModule(text, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText;
    const module = { exports: {} };
    const req = spec => spec.startsWith(".") ? load(path.resolve(path.dirname(file), spec) + ".ts") : require(spec);
    vm.runInNewContext(code, { module, exports: module.exports, require: req, Intl, Math, Number, String, Array, Object, JSON, Map, Date, RegExp, ...globals });
    cache.set(key, module.exports);
    return module.exports;
}
const failures = [];
let checks = 0;
// Fix round 3: an exception outside an ok() assertion is a harness error (exit 2), never a caught mutant.
process.on("uncaughtException", e => { console.log(`ERROR harness: ${e && e.stack ? e.stack.split("\n").slice(0, 3).join(" | ") : e}`); process.exit(2); });
const ok = (cond, msg) => { checks++; if (!cond) failures.push(msg); };

// ---- placer-tolerance: boxes 2 px apart both fit; 0.5 px apart or overlapping collide ----
const doc = { createElement: () => ({ getContext: () => null }), createElementNS: () => ({}) };
const R = load(path.join(SRC, "renderers.ts"), "\nexports.__Placer = Placer;\n", { document: doc });
const P = new R.__Placer();
P.add({ l: 0, t: 0, r: 40, b: 12 });
ok(P.free({ l: 42, t: 0, r: 80, b: 12 }), "placer: a box 2 px to the right must be free");
ok(P.free({ l: 0, t: 14, r: 40, b: 26 }), "placer: a box 2 px below must be free");
ok(!P.free({ l: 40.5, t: 0, r: 80, b: 12 }), "placer: a box 0.5 px away must collide");
ok(!P.free({ l: 30, t: 5, r: 60, b: 20 }), "placer: an overlapping box must collide");
// segmentHitsBox (item 2)
ok(typeof R.segmentHitsBox === "function" && R.segmentHitsBox(0, 5, 20, 5, { l: 5, t: 0, r: 10, b: 10 }), "segment through a box must hit");
ok(typeof R.segmentHitsBox === "function" && !R.segmentHitsBox(0, 20, 20, 20, { l: 5, t: 0, r: 10, b: 10 }), "segment below a box must miss");

// ---- format ----
const Fm = load(path.join(SRC, "format.ts"));
const F = new Fm.Formatters("en-US");
const d = new Date(2026, 0, 15);
ok(Fm.dateFn("MMM yy", F)(d) === "Jan 26", `yy: ${Fm.dateFn("MMM yy", F)(d)}`);
ok(Fm.dateFn("dd/MM/yyyy", F)(d) === "15/01/2026", `yyyy: ${Fm.dateFn("dd/MM/yyyy", F)(d)}`);
const none = { divisor: 1, suffix: "" };
const big = Fm.scaledNumber("0", F, none, 0, 0)(2e16);
ok(/e/.test(big) && big.length <= 10, `1e15 threshold: 2e16 printed ${big}`);
const under = Fm.scaledNumber("0", F, none, 0, 0)(9e14);
ok(!/e/.test(under), `under 1e15 stays plain: ${under}`);
ok(Fm.scaledNumber("0", F, none, 0, 0, true)(-36) === "−36", "signed gap -36");
ok(Fm.scaledNumber("0", F, none, 0, 0, true)(141) === "+141", "signed gap +141");

// ---- minus-zero fuzz (equivalence evidence for the removed strip) ----
let fuzzed = 0;
const zeroish = /^[-−+]0([.,]0*)?%$/;
for (const digits of [1, 2]) for (const signed of [false, true]) {
    const fn = Fm.percentFn(F, digits, "Unavailable", signed);
    const floor = Math.pow(10, -digits);
    const probes = [];
    for (let k = -40; k <= 40; k++) { const v = floor + k * Number.EPSILON * floor; probes.push(v, -v); }
    for (let i = 0; i < 20000; i++) { const v = (Math.random() * 3 - 1.5) * floor * (i % 7 + 1); probes.push(v); }
    for (const m of [0.5, 0.95, 0.999999, 1, 1.0000001, 1.04999, 1.05, 1.5, 9.99, 9.95]) probes.push(m * floor, -m * floor, m * floor * 10, -m * floor * 10);
    for (const v of probes) {
        fuzzed++;
        const s = fn(v);
        if (zeroish.test(s)) { failures.push(`percentFn(${digits},${signed})(${v}) -> ${s}`); break; }
    }
}
console.log(`FIX2-UNIT ${checks - failures.length}/${checks} checks passed; percent fuzz ${fuzzed} values, zero-looking outputs ${failures.filter(f => f.startsWith("percentFn")).length}`);
if (failures.length) { console.log(failures.map(f => `FAIL ${f}`).join("\n")); process.exit(1); }

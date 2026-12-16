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
// Fix round 6, item 8: one exponent letter, the uppercase E that Scientific prints.
ok(/E/.test(big) && !/e/.test(big) && big.length <= 10, `1e15 threshold: 2e16 printed ${big}`);
const under = Fm.scaledNumber("0", F, none, 0, 0)(9e14);
ok(!/e/.test(under), `under 1e15 stays plain: ${under}`);
ok(Fm.scaledNumber("0", F, none, 0, 0, true)(-36) === "−36", "signed gap -36");
ok(Fm.scaledNumber("0", F, none, 0, 0, true)(141) === "+141", "signed gap +141");

// ---- fix round 6, item 1: .NET standard numeric format strings, a hand-written table per English locale ----
// (format, value, expected text with {s} for the locale's currency symbol). Written by hand from the .NET standard
// numeric format strings page; negatives use U+2212 (the visual's one minus sign), exponent signs likewise.
const SYM = { "en-US": "$", "en-GB": "£", "en-AU": "$" };
// Fix round 13, L3: four rows now read as Power BI prints them (the shared oracle), not as the .NET page does: C puts a
// negative in parentheses in en-US and a minus sign in en-GB and en-AU ({n}: the oracle prints "($1,234.57)" and
// "-£1,234,567.89"), P puts a space before the percent sign, and Gn keeps n significant digits ("G6" at 9876543.21
// prints "9.87654e+6" in the oracle).
const NEG = { "en-US": ["(", ")"], "en-GB": ["−", ""], "en-AU": ["−", ""] };
// v1.0.0.10: the two bare "C" rows follow the canonical _shared numberFormat.ts (c-prints-number). MEASURED (owner, Power BI
// Desktop 2.159, 2026-11-24): a measure formatted "C" at -431 prints "-431.00" in the built-in Table, no symbol, no brackets;
// the shared file infers no thousands separator. C0, c2 and C3 are unchanged.
const STD = [
    ["C", 1234.5, "1234.50"], ["C0", 1234.5, "{s}1,235"], ["c2", 1234.5, "{s}1,234.50"], ["C", -1234.5, "−1234.50"],
    ["C3", 0.5, "{s}0.500"],
    ["N2", 1234.5, "1,234.50"], ["N0", 1234.5, "1,235"], ["N", 1234567.891, "1,234,567.89"], ["n1", -1234.56, "−1,234.6"],
    ["F2", 1234.5, "1234.50"], ["F", 0.125, "0.13"], ["F0", 2.5, "3"], ["f3", 1234567.5, "1234567.500"],
    ["P1", 0.25, "25.0 %"], ["P", 0.1234, "12.34 %"], ["P0", 0.5, "50 %"], ["p2", 12.5, "1,250.00 %"],
    ["E3", 1234.5, "1.235E+003"], ["e3", 1234.5, "1.235e+003"], ["E", 1234.5, "1.234500E+003"], ["E2", 0.000123, "1.23E−004"],
    ["G", 1234.5, "1234.5"], ["G", 0.25, "0.25"], ["g", -1234.5, "−1234.5"], ["G5", 1234567, "1.2346e+6"],
    ["D", 1234, "1234"], ["D6", 1234, "001234"], ["d", -42, "−42"],
    ["X", 255, "FF"], ["x4", 255, "00ff"], ["X", 3054, "BEE"], ["X8", 0, "00000000"],
];
for (const loc of Object.keys(SYM)) {
    const FL = new Fm.Formatters(loc);
    for (const [fmt, v, want0] of STD) {
        const want = want0.replace("{s}", SYM[loc]).replace("{n}", NEG[loc][0]).replace("{/n}", NEG[loc][1]);
        const got = new Fm.NumberFormat(fmt, FL).text(v);
        ok(got === want, `std ${loc} ${fmt} ${v}: got ${got}, want ${want}`);
    }
    // Ticks: the named rendering, never the letters ("C0, C200" before this round).
    const tk = (fmt, ticks, step) => Fm.tickTexts(new Fm.NumberFormat(fmt, FL), ticks, step, none, 0).join("|");
    ok(tk("C0", [0, 200, 400], 200) === `${SYM[loc]}0|${SYM[loc]}200|${SYM[loc]}400`, `std ticks ${loc} C0: ${tk("C0", [0, 200, 400], 200)}`);
    ok(tk("N0", [0, 2000, 4000], 2000) === "0|2,000|4,000", `std ticks ${loc} N0: ${tk("N0", [0, 2000, 4000], 2000)}`);
    ok(tk("P0", [0, 0.5, 1], 0.5) === "0%|50%|100%", `std ticks ${loc} P0: ${tk("P0", [0, 0.5, 1], 0.5)}`);
    ok(tk("X", [0, 0.5, 1, 1.5, 2], 0.5) === "0||1||2", `std ticks ${loc} X: ${tk("X", [0, 0.5, 1, 1.5, 2], 0.5)}`);
    ok(tk("X", [0, 100, 200], 100) === "0|64|C8", `std ticks ${loc} X: ${tk("X", [0, 100, 200], 100)}`);
    // Display units: a percent, exponent or hex format takes none; currency and number formats do.
    for (const [fmt, allowed] of [["C", true], ["N0", true], ["F2", true], ["P1", false], ["E3", false], ["X", false], ["D", true]]) {
        ok(new Fm.NumberFormat(fmt, FL).unitsAllowed === allowed, `std units ${loc} ${fmt}: ${!allowed}`);
    }
    ok(new Fm.NumberFormat("C", FL).currencyKnown, `std ${loc} C currency known`);
}
// Item 5: the currency is the host locale's own region, never a guessed one: "en" has none, so C and Currency say so.
// v1.0.0.10 (Neil 2026-12-16, "no symbol"): a bare C names no currency (Desktop 2.159 prints "-431.00"), so no notice in any locale.
ok(new Fm.NumberFormat("C", new Fm.Formatters("en")).currencyKnown, "std en C: bare C names no currency, no notice");
ok(!new Fm.NumberFormat("C2", new Fm.Formatters("en")).currencyKnown, "std en C2: no region, currency unknown");
ok(!new Fm.NumberFormat("Currency", new Fm.Formatters("en")).currencyKnown, "named en Currency: no region, currency unknown");
ok(new Fm.NumberFormat("Currency", new Fm.Formatters("en")).text(12.5) === "12.5", `named en Currency prints the general form: ${new Fm.NumberFormat("Currency", new Fm.Formatters("en")).text(12.5)}`);
ok(new Fm.NumberFormat("Currency", new Fm.Formatters("en-GB")).text(12.5) === "£12.50", "named en-GB Currency: pounds");
// Not standard strings: two letters, a letter with three digits, a custom mask.
for (const [fmt, v, want] of [["CC", 5, "CC"], ["N123", 5, "N123"], ["0.0", 5, "5.0"]]) {
    const got = new Fm.NumberFormat(fmt, F).text(v);
    ok(got === want, `not standard ${fmt}: got ${got}, want ${want}`);
}

// ---- fix round 6, item 8: the fixed-point/exponent switch is the stated one (more than 20 decimals) ----
ok(Fm.decimalsFor(5e-10) === 10 && Fm.decimalsFor(2e-9) === 9 && Fm.decimalsFor(5e-21) === 21 && Fm.decimalsFor(0.25) === 2,
    `decimalsFor: 5e-10 ${Fm.decimalsFor(5e-10)}, 2e-9 ${Fm.decimalsFor(2e-9)}, 5e-21 ${Fm.decimalsFor(5e-21)}, 0.25 ${Fm.decimalsFor(0.25)}`);
// The tolerance is relative: a large step formed as step x 10^shift / divisor carries a rounding error far above 1e-9
// in absolute terms (0.07 x 1e11 = 7000000000.000001) and still needs no decimals.
ok(Fm.decimalsFor(0.07 * 1e11) === 0 && Fm.decimalsFor(0.1 * 3 * 1e9) === 0,
    `decimalsFor large inexact: 0.07e11 ${Fm.decimalsFor(0.07 * 1e11)}, 0.3e9 ${Fm.decimalsFor(0.1 * 3 * 1e9)}`);
const t8 = (ticks, step) => Fm.tickTexts(new Fm.NumberFormat("0.00", F), ticks, step, none, 2).join("|");
ok(t8([0, 5e-10, 1e-9], 5e-10) === "0.0000000000|0.0000000005|0.0000000010", `3e-9 axis fixed: ${t8([0, 5e-10, 1e-9], 5e-10)}`);
ok(t8([0, 5e-22, 1e-21], 5e-22) === "0|5.0E−22|1.0E−21", `exponent axis: zero is 0, uppercase E: ${t8([0, 5e-22, 1e-21], 5e-22)}`);

// ---- fix round 6, item 10: an exponent carries no display units. Fix round 13, L3: no engineering masks; Power BI keeps
// one significant integer digit, padded to the zero placeholders (oracle: "00.0E+0" at 99.5 prints "01.0E+2") ----
for (const [fmt, v, o, want] of [["##0.0E+0", 12345, {}, "1.2E+4"], ["##0.0E+0", 12000, {}, "1.2E+4"], ["##0.0E+0", 0.0137, {}, "1.4E−2"],
    ["##0.0E+0", 999999, {}, "1.0E+6"], ["##0.0E+0", 1234567, {}, "1.2E+6"], ["00.0E+0", 12345, {}, "01.2E+4"], ["00.0E+0", 1234, {}, "01.2E+3"],
    ["0.0E+0", 88000, { divisor: 1e3, unit: "K" }, "8.8E+4"], ["Currency", 8e299, { divisor: 1e9, unit: "bn", signed: true, digits: [0, 3] }, "+$8.000E+299"],
    ["0.0", 2e25, { divisor: 1e9, unit: "bn" }, "2.000E+25"]]) {
    const got = new Fm.NumberFormat(fmt, F).text(v, o);
    ok(got === want, `item 10 ${fmt} ${v} ${JSON.stringify(o)}: got ${got}, want ${want}`);
}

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

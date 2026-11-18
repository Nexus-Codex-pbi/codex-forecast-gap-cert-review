// Fix round 3 unit checks on production source (transpiled in memory, nothing written).
// Each check is named. An assertion failure prints FAIL and exits 1; any other exception (load error,
// harness bug, timeout outside an assertion) prints ERROR and exits 2; an empty selection exits 2.
// Usage: node tests/fix3-unit.cjs [name-substring ...]
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const ts = require("typescript");
const SRC = path.resolve(__dirname, "../src");

class AssertionFailure extends Error {}
const assert = (cond, msg) => { if (!cond) throw new AssertionFailure(typeof msg === "function" ? msg() : msg); };

const cache = new Map();
function load(file, extra = "", globals = {}) {
    const key = file + extra;
    if (cache.has(key)) return cache.get(key);
    const text = fs.readFileSync(file, "utf8") + extra;
    const code = ts.transpileModule(text, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText;
    const module = { exports: {} };
    const req = spec => spec.startsWith(".") ? load(path.resolve(path.dirname(file), spec) + ".ts") : require(spec);
    const context = vm.createContext({ module, exports: module.exports, require: req, Intl, Math, Number, String, Array, Object, JSON, Map, Date, RegExp, ...globals });
    vm.runInContext(code, context);
    module.context = context;
    cache.set(key, module.exports);
    return module.exports;
}
const doc = { createElement: () => ({ getContext: () => null }), createElementNS: () => ({}) };
const Fm = () => load(path.join(SRC, "format.ts"));
const Rn = () => load(path.join(SRC, "renderers.ts"), "\nexports.__ctx = true;\n", { document: doc });

// ---- independent locale reader: digits and decimal separator come from Intl directly, not production ----
function reader(locale) {
    const digits = new Intl.NumberFormat(locale, { useGrouping: false }).format(9876543210);
    const map = new Map();
    const d = Array.from(digits);
    "9876543210".split("").forEach((latin, i) => map.set(d[i], latin));
    const dec = new Intl.NumberFormat(locale, { minimumFractionDigits: 1 }).formatToParts(1.5).find(p => p.type === "decimal").value;
    return text => {
        let out = "", seen = false;
        for (const ch of Array.from(text)) {
            if (map.has(ch)) { out += map.get(ch); seen = true; } else if (ch === dec || (ch === "." && dec !== ",")) out += ".";
        }
        return { value: seen ? Number(out) : NaN, negative: /[-−(]/.test(text) };
    };
}

const CHECKS = [];
const check = (name, fn) => CHECKS.push([name, fn]);

// ---------------- Item 1: non-Latin digits keep sign and value ----------------
// Fix round 4: English locales only (owner, 2026-11-17); the check name is kept for history.
const LOCALES = ["en-US", "en-GB", "en-AU"];
check("U1-non-latin-sign-and-value", () => {
    const F0 = Fm();
    const bad = [];
    let n = 0;
    for (const locale of LOCALES) {
        const read = reader(locale);
        const F = new F0.Formatters(locale);
        const none = { divisor: 1, suffix: "" };
        const fns = [
            ["model $0.0", F0.modelNumber("$0.0", F), 1],
            ["model 0.0;(0.0)", F0.modelNumber("0.0;(0.0)", F), 1],
            ["model $#,0.00;($#,0.00)", F0.modelNumber("$#,0.00;($#,0.00)", F), 2],
            ["model 0.0", F0.modelNumber("0.0", F), 1],
            ["model \\R 0.0 literal", F0.modelNumber("\\R 0.0", F), 1],
            ["scaled 0", F0.scaledNumber("0", F, none, 0, 0), 0],
            ["scaled $0.0", F0.scaledNumber("$0.0", F, none, 1, 1), 1],
            ["scaled signed 0", F0.scaledNumber("0", F, none, 0, 0, true), 0],
            ["scaled 0.0% (fraction input)", F0.scaledNumber("0.0%", F, none, 1, 1), 1, 100],
            ["percentFn 1", F0.percentFn(F, 1, "Unavailable"), 1],
            ["percentFn signed 1", F0.percentFn(F, 1, "Unavailable", true), 1],
        ];
        for (const [label, fn, digits, scale = 1] of fns) {
            for (const v of [-40, -1.25, -0.04, -0.06, 0, 0.04, 0.06, 1.25, 40, -1234.5]) {
                n++;
                const text = fn(v);
                const r = read(text);
                const shown = Math.abs(v * scale);
                const want = Math.round(shown * Math.pow(10, digits)) / Math.pow(10, digits);
                // percentFn prints "<0.1%" for tiny values: the floor text carries the floor, not zero.
                const floorCase = label.startsWith("percentFn") && shown > 0 && shown < Math.pow(10, -digits);
                const wantNeg = v < 0 && (want !== 0 || floorCase);
                // Unsigned percentFn serves MAPE/APE (never negative): its floor text "<0.1%" carries no sign.
                if (floorCase) { if (r.negative !== wantNeg && label.includes("signed")) bad.push([locale, label, v, text, "floor sign"]); continue; }
                if (!(Math.abs(r.value - want) < 1e-9)) bad.push([locale, label, v, text, `value ${r.value} != ${want}`]);
                if (r.negative !== wantNeg) bad.push([locale, label, v, text, `negative ${r.negative} != ${wantNeg}`]);
            }
        }
    }
    const per = LOCALES.map(l => `${l} ${bad.filter(b => b[0] === l).length}`).join(", ");
    console.log(`    U1 ${n} formatted values across ${LOCALES.join(", ")}; wrong ${bad.length} (${per})`);
    assert(!bad.length, () => `${bad.length} wrong: ${JSON.stringify(LOCALES.flatMap(l => bad.filter(b => b[0] === l).slice(0, 2)))}`);
});

// ---------------- Item 2: ticks terminate within a bound and stay finite ----------------
check("U2-subnormal-ticks-bounded-finite", () => {
    const R = Rn();
    const ctx = R.__ctx && cache.get(path.join(SRC, "renderers.ts") + "\nexports.__ctx = true;\n");
    const MIN = Number.MIN_VALUE;
    const domains = [[-MIN, MIN], [0, MIN], [-MIN, 0], [0, 2 * MIN], [-3 * MIN, 7 * MIN], [0, 1e-310], [-1e-308, 1e-308],
        [0, Number.MAX_VALUE], [-Number.MAX_VALUE, Number.MAX_VALUE], [0, 120], [-35, 30], [0, 1], [0, 1e-300], [-2.5e-320, 0]];
    const bad = [];
    let calls = 0;
    const context = vm.createContext({ niceTicks: R.niceTicks, out: null });
    for (const [lo, hi] of domains) for (const count of [1, 2, 3, 5, 8]) {
        calls++;
        context.lo = lo; context.hi = hi; context.count = count;
        let res;
        try { res = vm.runInContext("niceTicks(lo, hi, count)", context, { timeout: 500 }); }
        catch (e) { if (/timed out/.test(String(e))) { bad.push([lo, hi, count, "did not terminate in 500 ms"]); continue; } throw e; }
        const t = res.ticks;
        // Operation bound: at most count + 3 ticks; at least two; finite, strictly ascending, covering the domain.
        if (!Array.isArray(t) || t.length < 2 || t.length > count + 3) { bad.push([lo, hi, count, `tick count ${t && t.length}`]); continue; }
        if (!t.every(Number.isFinite) || !Number.isFinite(res.step)) bad.push([lo, hi, count, `non-finite ${t} step ${res.step}`]);
        if (!t.every((v, i) => i === 0 || v > t[i - 1])) bad.push([lo, hi, count, `not ascending ${t}`]);
        if (!(t[0] <= lo && t[t.length - 1] >= hi)) bad.push([lo, hi, count, `does not cover ${t}`]);
    }
    console.log(`    U2 ${calls} niceTicks calls; wrong ${bad.length}`);
    assert(!bad.length, () => `${bad.length} wrong: ${JSON.stringify(bad.slice(0, 6))}`);
    // Unchanged nice ticks for ordinary data (control): 0..120 in 3 -> 0,50,100,150; -35..30 in 5 -> -40..40 by 20.
    const a = R.niceTicks(0, 120, 3).ticks.join(","), b = R.niceTicks(-35, 30, 5).ticks.join(",");
    assert(a === "0,50,100,150", `0..120: ${a}`);
    assert(b === "-40,-20,0,20,40", `-35..30: ${b}`);
});

// ---------------- Item 5: percent formats never print Infinity for a finite value ----------------
check("U5-percent-extreme-finite-text", () => {
    const F0 = Fm();
    const F = new F0.Formatters("en-US");
    const none = { divisor: 1, suffix: "" };
    const bad = [];
    const values = [1e308, 5e307, -5e307, Number.MAX_VALUE, -Number.MAX_VALUE, 1.8e306, 1e16, 2e13];
    const fns = [["scaled 0.0%", F0.scaledNumber("0.0%", F, none, 1, 1)], ["scaled signed 0.0%", F0.scaledNumber("0.0%", F, none, 1, 1, true)],
        ["model 0.0%", F0.modelNumber("0.0%", F)], ["model 0%;(0%)", F0.modelNumber("0%;(0%)", F)]];
    for (const [label, fn] of fns) for (const v of values) {
        const text = fn(v);
        if (/Infinity|∞|NaN/.test(text) || !/%/.test(text)) { bad.push([label, v, text]); continue; }
        // Value check: mantissa x 10^exp, or a plain number, must equal |v| * 100 to 2 significant digits.
        // Fix round 6, item 8: the exponent letter is now the uppercase E (the reader took only "e" and read 1.0E+310% as 1.0).
        const m = text.replace(/[,\s]/g, "").match(/([0-9.]+)(?:E\+?(-?\d+))?%/);
        const got = m ? Number(m[1]) * Math.pow(10, Number(m[2] || 0) - 300) : NaN;
        const want = Math.abs(v) * 1e-298;
        if (!(Math.abs(got - want) <= Math.abs(want) * 0.06)) bad.push([label, v, text, `value ${got} != ${want} (x1e300)`]);
        if ((v < 0) !== /[-−(]/.test(text)) bad.push([label, v, text, "sign"]);
    }
    console.log(`    U5 ${fns.length * values.length} extreme percent values; wrong ${bad.length}`);
    assert(!bad.length, () => `${bad.length} wrong: ${JSON.stringify(bad.slice(0, 6))}`);
});

function main() {
    const wanted = process.argv.slice(2);
    const selected = CHECKS.filter(([name]) => !wanted.length || wanted.some(w => name.includes(w)));
    if (!selected.length) { console.log(`ERROR no checks selected by ${JSON.stringify(wanted)}`); process.exit(2); }
    let fails = 0, errors = 0;
    for (const [name, fn] of selected) {
        try { fn(); console.log(`PASS ${name}`); }
        catch (e) {
            if (e instanceof AssertionFailure) { fails++; console.log(`FAIL ${name}: ${e.message.slice(0, 900)}`); }
            else { errors++; console.log(`ERROR ${name}: ${e && e.stack ? e.stack.split("\n").slice(0, 3).join(" | ") : e}`); }
        }
    }
    console.log(`FIX3-UNIT ${selected.length - fails - errors}/${selected.length} checks passed; ${errors} harness errors`);
    process.exit(errors ? 2 : fails ? 1 : 0);
}
main();

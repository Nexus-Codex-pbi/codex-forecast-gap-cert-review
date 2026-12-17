const fs = require("fs");
// Fix round 3: any exception outside a named fixture comparison is a harness error, exit 2.
process.on("uncaughtException", e => { console.log(`ERROR harness: ${String(e && e.stack || e).split("\n").slice(0, 3).join(" | ")}`); process.exit(2); });
const ts = require("typescript");
const vm = require("vm");
const {execFileSync} = require("child_process");
const source = fs.readFileSync("src/model.ts", "utf8");
const cases = JSON.parse(fs.readFileSync("tests/cases.json", "utf8"))
    .concat(JSON.parse(fs.readFileSync("tests/cases-random.json", "utf8")));
const expected = JSON.parse(execFileSync("python3", ["-B", "tests/reference.py"], {input: JSON.stringify(cases), maxBuffer: 256*1024*1024}));
const tags = {"@@MIN":Number.MIN_VALUE,"@@MAX":Number.MAX_VALUE,"@@-MAX":-Number.MAX_VALUE,"@@NaN":NaN,"@@Inf":Infinity};
const decode = v => Object.hasOwn(tags,v) ? tags[v] : v;
function load(text) {
    const code = ts.transpileModule(text, {compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText;
    const context = {exports:{},DataView,ArrayBuffer,Math,Number,BigInt};
    vm.runInNewContext(code, context);
    return context.exports.compute;
}
const ulpView = new DataView(new ArrayBuffer(8));
function ordered(x) {
    ulpView.setFloat64(0, x); const v = ulpView.getBigInt64(0);
    return v < 0n ? -(v & 0x7fffffffffffffffn) : v;
}
function ulps(x, y) { const d = ordered(x) - ordered(y); return d < 0n ? -d : d; }
let worstUlps = 0n;
function compare(a,b,path) {
    if (typeof b === "number") {
        // Tolerance: 2 units in the last place of the correctly rounded Fraction reference.
        if (typeof a !== "number" || !Number.isFinite(a) || ulps(a, b) > 2n) return `${path}: ${a} != ${b} (${typeof a === "number" ? ulps(a, b) : "?"} ulps)`;
    } else if (typeof b === "boolean") { if (a !== b) return `${path}: ${a} != ${b}`; }
    else if (b === null) { if (a !== null) return `${path}: ${a} != null`; }
    else if (Array.isArray(b)) {
        if (!Array.isArray(a) || a.length !== b.length) return `${path}: cardinality`;
        for (let i=0;i<b.length;i++) { const error=compare(a[i],b[i],`${path}[${i}]`); if(error)return error; }
    } else for(const key of Object.keys(b)){const error=compare(a[key],b[key],`${path}.${key}`);if(error)return error;}
    return null;
}
function check(text) {
    const compute=load(text), failures=[];
    cases.forEach((c,i)=>{
        const result=compute(c.pairs.map(([actual,forecast])=>({actual:decode(actual),forecast:decode(forecast)})));
        const failure=compare(result,expected[i],c.name);
        if(failure) failures.push(failure);
        // Named expectations written by hand, independent of the Fraction oracle.
        if(c.expectBias!==undefined && (typeof result.bias!=="number" || Math.abs(result.bias-c.expectBias)>1e-12))
            failures.push(`${c.name}.bias: ${result.bias} != hand-computed ${c.expectBias}`);
        if(!failure) for(const k of ["mape","bias","wape"]) if(typeof expected[i][k]==="number"){const u=ulps(result[k],expected[i][k]); if(u>worstUlps)worstUlps=u;}
    });
    return failures;
}
// Fix round 3: an exception while loading or running production code is a harness error (exit 2); only a
// named fixture mismatch (FAIL line, exit 1) counts as a finding.
let failures;
try { failures=check(source); }
catch(error){ console.log(`ERROR harness: ${String(error && error.stack || error).split("\n").slice(0,3).join(" | ")}`); process.exit(2); }
if(failures.length){
    const failing=new Set(failures.map(f=>f.split(/[.:]/)[0])).size;
    console.log(failures.map(f=>`FAIL ${f}`).join("\n"));
    console.log(`MODEL ${cases.length-failing}/${cases.length} independent fixtures passed; ${failures.length} mismatches`);
    process.exit(1);
}
console.log(`MODEL ${cases.length}/${cases.length} independent fixtures passed; worst mape/bias/wape distance ${worstUlps} ulps (tolerance 2)`);
if(process.argv.includes("--mutations")){
    const mutations=[
        ["gap-sign","a - f : null","f - a : null"],
        ["ape-signed","(delta < 0n ? -delta : delta) * 100n","delta * 100n"],
        ["bias-sign","(fSum - aSum) * 100n","(aSum - fSum) * 100n"],
        ["above-direction","if (a > f)","if (a < f)"],
        ["skip-count","model.skipped++","model.skipped += 0"],
        ["zero-count","model.zeroActual++","model.zeroActual += 0"],
        ["mean-denominator","BigInt(apeCount) << 1074n","BigInt(apeCount + 1) << 1074n"],
        ["text-coercion",'typeof v === "number" && Number.isFinite(v)','Number.isFinite(Number(v))'],
        ["ratio-precision-49","n.toString(2).length - 54","n.toString(2).length - 49"],
        ["negative-sum-flag","model.negativeSum = aSum < 0n;","model.negativeSum = aSum <= 0n;"],
        ["bias-signed-denominator","ratio((fSum - aSum) * 100n, aSum < 0n ? -aSum : aSum)","ratio((fSum - aSum) * 100n, aSum)"]
    ];
    for(const [name,anchor,replacement] of mutations){
        if(source.split(anchor).length!==2) throw Error(`${name}: mutation anchor not unique`);
        let caught;
        try { caught=check(source.replace(anchor,replacement)); }
        catch(error) { console.error(`HARNESS ERROR ${name}: ${error.stack}`);process.exit(2); }
        if(!caught.length){console.log(`FAIL SURVIVED ${name}`);process.exit(1);}
        console.log(`CAUGHT ${name}: ${caught[0]}`);
    }
    console.log(`MUTATIONS ${mutations.length}/${mutations.length} caught; 0 harness errors`);
}

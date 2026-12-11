// Gate runner. Runs EVERY gate (a failure never stops the run), writes one receipt per gate, prints one total line per
// gate and a final tally, and exits 1 if any gate failed. fix4-fix8 were never gates (their checks ran only as mutant
// catchers), so a catcher could fail on the head unseen; they now run with fix9-fix11. Usage: node tests/gates.cjs [--skip name,name] [--only name,name]
const fs=require("fs"),{spawnSync}=require("child_process");
fs.mkdirSync("tests/out/receipts",{recursive:true});
const commands=[
 ["typecheck","npx",["--no-install","tsc","--noEmit","-p","tsconfig.json"]],
 ["eslint","npx",["--no-install","eslint","src"]],
 ["audit","npm",["audit","--cache",".tmp/npm-cache"]],
 ["schema","node",["tests/schema-check.cjs"]],
 ["model-mutations","node",["tests/model-tests.cjs","--mutations"]],
 ["pane-layout","node",["tests/pane-layout.cjs"]],
 ["preflight","python3",["-B","../scripts/preflight-cert-invariants.py"]],
 ["package","npm",["run","package"]],
 ["package-check","python3",["-B","tests/package-check.py"]],
 ["build","node",["tests/build.cjs"]],
 ["load-before","uptime",[]],
 ["browser","python3",["-B","tests/browser.py"]],
 ["load-after","uptime",[]],
 ["fix1","python3",["-B","tests/fix1.py"]],
 ["fix2","python3",["-B","tests/fix2.py"]],
 ["fix2-unit","node",["tests/fix2-unit.cjs"]],
 ["fix3","python3",["-B","tests/fix3.py"]],
 ["fix3-unit","node",["tests/fix3-unit.cjs"]],
 ["sheets","python3",["-B","tests/sheets.py"]],
 ["sheets-fix3","python3",["-B","tests/sheets.py","--fix3"]],
 ["fix4","python3",["-B","tests/fix4.py"]],
 ["fix5","python3",["-B","tests/fix5.py"]],
 ["fix6","python3",["-B","tests/fix6.py"]],
 ["fix7","python3",["-B","tests/fix7.py"]],
 ["fix8","python3",["-B","tests/fix8.py"]],
 ["fix9","python3",["-B","tests/fix9.py"]],
 ["fix10","python3",["-B","tests/fix10.py"]],
 ["fix11","python3",["-B","tests/fix11.py"]],
 ["fix12","python3",["-B","tests/fix12.py"]],
 ["fix13","python3",["-B","tests/fix13.py"]],
 ["fix14","python3",["-B","tests/fix14.py"]],
 ["fix16","python3",["-B","tests/fix16.py"]],
 ["g2","python3",["-B","tests/g2.py"]],
 ["g3","python3",["-B","tests/g3.py"]],
 ["g4","python3",["-B","tests/g4.py"]],
 ["g6","python3",["-B","tests/g6.py"]],
 ["mutate-self-test","python3",["-B","tests/mutate.py","--self-test"]],
 ["load-mutations","uptime",[]],
 ["mutations","python3",["-B","tests/mutate.py"]],
 ["load-end","uptime",[]]
];
const arg=k=>{const i=process.argv.indexOf(k);return i<0?null:new Set(process.argv[i+1].split(","));};
const skip=arg("--skip")||new Set(),only=arg("--only");
// The gate's own total: the last output line that states a count or a verdict, else the last non-empty line.
const total=text=>{
 const lines=(text||"").split("\n").map(s=>s.trim()).filter(Boolean);
 const counted=lines.filter(s=>/\b(\d+\s*\/\s*\d+|passed|failed|total|vulnerabilit|PASS|FAIL|ERROR|caught|survived)\b/i.test(s));
 return (counted.length?counted[counted.length-1]:lines[lines.length-1]||"(no output)").slice(0,200);
};
const results=[];
for(const [name,bin,args]of commands){
 if(skip.has(name)||(only&&!only.has(name)))continue;
 const start=Date.now();
 const r=spawnSync(bin,args,{encoding:"utf8",maxBuffer:64*1024*1024});
 const receipt={name,command:[bin,...args].join(" "),exit:r.status,elapsedMs:Date.now()-start,stdout:r.stdout,stderr:r.stderr,error:r.error?.message};
 fs.writeFileSync(`tests/out/receipts/${name}.json`,JSON.stringify(receipt,null,2));
 results.push(receipt);
 console.log(`GATE ${name}: ${r.status===0?"pass":"FAIL"} (exit ${r.status}, ${receipt.elapsedMs} ms) ${total((r.stdout||"")+"\n"+(r.stderr||""))}`);
}
fs.writeFileSync("tests/out/gates.json",JSON.stringify(results,null,2));
const failed=results.filter(r=>r.exit!==0).map(r=>r.name);
console.log(`GATES ${results.length-failed.length}/${results.length} passed; failed: ${failed.length?failed.join(", "):"none"}`);
if(failed.length)process.exitCode=1;

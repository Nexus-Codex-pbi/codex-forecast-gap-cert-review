const fs=require("fs"),{spawnSync}=require("child_process");
fs.mkdirSync("tests/out/receipts",{recursive:true});
const commands=[
 ["typecheck","npx",["--no-install","tsc","--noEmit","-p","tsconfig.json"]],
 ["eslint","npx",["--no-install","eslint","src"]],
 ["audit","npm",["audit","--cache",".tmp/npm-cache"]],
 ["schema","node",["tests/schema-check.cjs"]],
 ["model-mutations","node",["tests/model-tests.cjs","--mutations"]],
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
 ["mutate-self-test","python3",["-B","tests/mutate.py","--self-test"]],
 ["load-mutations","uptime",[]],
 ["mutations","python3",["-B","tests/mutate.py"]],
 ["load-end","uptime",[]]
];
const results=[];
for(const [name,bin,args]of commands){
 const start=Date.now();
 const r=spawnSync(bin,args,{encoding:"utf8",maxBuffer:32*1024*1024});
 const receipt={name,command:[bin,...args].join(" "),exit:r.status,elapsedMs:Date.now()-start,stdout:r.stdout,stderr:r.stderr,error:r.error?.message};
 fs.writeFileSync(`tests/out/receipts/${name}.json`,JSON.stringify(receipt,null,2));
 results.push(receipt);
 console.log(`${name}: exit ${r.status}, ${receipt.elapsedMs} ms`);
 if(r.status!==0)console.log((r.stdout||"")+(r.stderr||""));
 if(r.status!==0 && name!=="preflight")break;
}
fs.writeFileSync("tests/out/gates.json",JSON.stringify(results,null,2));
if(results.some(r=>r.exit!==0))process.exitCode=1;

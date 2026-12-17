const fs=require("fs"), assert=require("assert");
const Ajv=require("ajv");
const cap=JSON.parse(fs.readFileSync("capabilities.json"));
const schema=JSON.parse(fs.readFileSync("node_modules/powerbi-visuals-api/schema.capabilities.json"));
const ajv=new Ajv({strict:false,allErrors:true});
assert(ajv.validate(schema,cap),JSON.stringify(ajv.errors));
assert.equal(cap.dataViewMappings.length,1);
// Card #1184 (G4): seven optional roles after the three, every one max 1 and bound in the one mapping.
const OPTIONAL=["eventNote","eventType","shift","onQueue","offQueue","staffStatus","scheduled"];
assert.deepEqual(cap.dataRoles.map(r=>r.name),["period","actual","forecast",...OPTIONAL]);
assert(cap.dataViewMappings[0].conditions.every(c=>OPTIONAL.every(r=>c[r]&&c[r].max===1)));
assert.deepEqual(cap.dataViewMappings[0].categorical.values.select.map(s=>s.bind.to),["actual","forecast",...OPTIONAL]);
// Card #1184 (G4): the shared chart kit is the canonical copy, byte for byte (hand-vendored, never generated).
assert(fs.readFileSync("../_shared/charts/chartKit.ts").equals(fs.readFileSync("src/shared/chartKit.ts")),"chartKit.ts differs from _shared/charts");
assert.equal(cap.dataViewMappings[0].categorical.categories.dataReductionAlgorithm.window.count,1000);
// Card #1184 (G3, 2026-12-10): cross-highlight and Period drill-down are on; the drill role keeps max 1 (Microsoft's rule).
assert.equal(cap.supportsHighlight,true);
assert.deepEqual(cap.drilldown,{roles:["period"]});
assert(cap.dataViewMappings[0].conditions.every(c=>c.period&&c.period.max===1));
for(const group of ["formatting","licensing"]){
 for(const file of fs.readdirSync(`../_shared/${group}`).filter(f=>f.endsWith(".ts"))){
   assert(fs.readFileSync(`../_shared/${group}/${file}`).equals(fs.readFileSync(`src/shared/${file}`)),file);
 }
}
console.log("SCHEMA OK: API 5.11.0; 3 roles + 7 optional; chart kit canonical; 1 mapping; 1000-row window; highlight + Period drill; canonical vendors byte-identical");

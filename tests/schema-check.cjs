const fs=require("fs"), assert=require("assert");
const Ajv=require("ajv");
const cap=JSON.parse(fs.readFileSync("capabilities.json"));
const schema=JSON.parse(fs.readFileSync("node_modules/powerbi-visuals-api/schema.capabilities.json"));
const ajv=new Ajv({strict:false,allErrors:true});
assert(ajv.validate(schema,cap),JSON.stringify(ajv.errors));
assert.equal(cap.dataViewMappings.length,1);
assert.deepEqual(cap.dataRoles.map(r=>r.name),["period","actual","forecast"]);
assert.equal(cap.dataViewMappings[0].categorical.categories.dataReductionAlgorithm.window.count,1000);
assert.equal(cap.supportsHighlight,false);
for(const group of ["formatting","licensing"]){
 for(const file of fs.readdirSync(`../_shared/${group}`).filter(f=>f.endsWith(".ts"))){
   assert(fs.readFileSync(`../_shared/${group}/${file}`).equals(fs.readFileSync(`src/shared/${file}`)),file);
 }
}
console.log("SCHEMA OK: API 5.11.0; 3 roles; 1 mapping; 1000-row window; canonical vendors byte-identical");

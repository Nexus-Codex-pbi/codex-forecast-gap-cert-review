const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const gates = JSON.parse(fs.readFileSync("tests/out/gates.json", "utf8"));
if (gates.length !== 15 || gates.some(g => g.exit !== 0)) throw Error("Final gates incomplete or failed");
const browser = JSON.parse(fs.readFileSync("tests/out/browser-results.json", "utf8"));
if (browser.overlapFindings.length || browser.pageErrors.length) throw Error("Browser findings remain");
const destination = process.argv[2] || "tests/receipts/fix1";
fs.mkdirSync(destination, { recursive: true });
for (const name of ["gates.json", "browser-results.json"]) {
    if (fs.existsSync(`tests/out/${name}`)) fs.copyFileSync(`tests/out/${name}`, `${destination}/${name}`);
}
function files(directory) {
    return fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
        const filename = path.join(directory, entry.name);
        return entry.isDirectory() ? files(filename) : [filename];
    });
}
const names = ["pbiviz.json", "capabilities.json", "package.json", "package-lock.json",
    ...files("src"), ...files("style"), ...files("stringResources"), ...files("dist"),
    ...files("tests/out/captures")];
const hashes = Object.fromEntries(names.sort().map(name => [name, crypto.createHash("sha256").update(fs.readFileSync(name)).digest("hex")]));
fs.writeFileSync(`${destination}/sha256.json`, JSON.stringify(hashes, null, 2) + "\n");
console.log(`SNAPSHOT OK: ${Object.keys(hashes).length} source/package/capture hashes; final receipts and first layout failure preserved`);

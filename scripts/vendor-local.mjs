import { readdirSync, copyFileSync, mkdirSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
mkdirSync(resolve(root, "src/shared"), { recursive: true });
for (const group of ["formatting", "licensing"]) {
    const from = resolve(root, "../_shared", group);
    for (const file of readdirSync(from).filter(f => f.endsWith(".ts"))) {
        copyFileSync(resolve(from, file), resolve(root, "src/shared", file));
    }
}
console.log("Canonical formatting and licensing copied unchanged to this visual only.");

// Affiche les fichiers précachés par le service worker construit (dist/sw.js).
import { readFileSync } from "node:fs";

const sw = readFileSync(new URL("../dist/sw.js", import.meta.url), "utf8");
const urls = [...new Set([...sw.matchAll(/"url":"([^"]+)"/g)].map((m) => m[1]))];
console.log(`${urls.length} fichiers précachés :`);
for (const u of urls) console.log(`  ${u}`);

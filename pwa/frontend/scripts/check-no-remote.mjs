// Vérifie qu'aucun fichier du build (dist/) ne référence un CDN ou une API distante connue.
// Usage : node scripts/check-no-remote.mjs   (après pnpm build)
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const DIST = fileURLToPath(new URL("../dist/", import.meta.url));
const SUSPECTS = /https?:\/\/(?:[a-z0-9-]+\.)*(?:googleapis\.com|gstatic\.com|jsdelivr\.net|unpkg\.com|cdnjs|cloudflare\.com|tfhub\.dev|kaggle\.com|fonts\.)[^\s"'`)]*/gi;

function walk(dir) {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}

let found = 0;
for (const file of walk(DIST)) {
  if (!/\.(js|mjs|html|css|webmanifest|json)$/.test(file)) continue;
  const hits = [...new Set(readFileSync(file, "utf8").match(SUSPECTS) ?? [])];
  for (const h of hits) {
    found += 1;
    console.log(`${file.replace(DIST, "dist/")} : ${h}`);
  }
}
console.log(found ? `${found} référence(s) distante(s) trouvée(s).` : "Aucune référence à un CDN ou une API distante dans dist/.");

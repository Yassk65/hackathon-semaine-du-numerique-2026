// Dev : évalue un ou plusieurs réglages de détection sur bench/images/ (Chrome + `pnpm dev`).
// Prérequis : node bench/fetch-images.mjs (photos Commons) puis python bench/make-closeups.py.
// Usage : node bench/run.mjs [nomConfig...]   -> bench/out/<config>/*.jpg annotés
import { chromium } from "playwright-core";
import { mkdirSync, readdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const DEV = process.env.BENCH_BASE || "http://127.0.0.1:5173";
const IMG = fileURLToPath(new URL("./images/", import.meta.url));
const OUT = fileURLToPath(new URL("./out/", import.meta.url));

const CONFIGS = {
  // Réglage livré (DEFAULT_CONFIG dans src/photo/pipeline.ts)
  final: { faceTiles: [2, 3], objectTiles: [2], faceThreshold: 0.35, objectThreshold: 0.25, detectPx: 640, plates: true },
  // Variantes pour comparaison
  noplates: { faceTiles: [2, 3], objectTiles: [2], faceThreshold: 0.35, objectThreshold: 0.25, detectPx: 640, plates: false },
  tiles3: { faceTiles: [2, 3], objectTiles: [2, 3], faceThreshold: 0.35, objectThreshold: 0.25, detectPx: 640, plates: true },
};

const names = process.argv.slice(2).length ? process.argv.slice(2) : ["final"];
const files = readdirSync(IMG).filter((f) => /\.(jpe?g|png)$/i.test(f)).map((f) => IMG + f);

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage();
page.on("console", (m) => m.type() === "error" && console.log("console:", m.text()));
if (process.env.BENCH_CPU) {
  // Bridage CPU (ex. 4 ≈ téléphone Android milieu de gamme) pour estimer le temps réel
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: Number(process.env.BENCH_CPU) });
}
await page.goto(`${DEV}/bench.html`);
await page.getByText("prêt").waitFor({ timeout: 60_000 });
await page.setInputFiles("#files", files);

for (const name of names) {
  const res = await page.evaluate(async (cfg) => {
    const input = document.getElementById("files");
    return window.__bench([...input.files], cfg);
  }, CONFIGS[name]);
  mkdirSync(`${OUT}${name}`, { recursive: true });
  const tot = { face: 0, person: 0, vehicle: 0, plate: 0 };
  for (const r of res) {
    writeFileSync(`${OUT}${name}/${r.name}`, Buffer.from(r.url.split(",")[1], "base64"));
    for (const k of Object.keys(tot)) tot[k] += r.counts[k];
    if (r.error) console.log(name, r.name, "ERREUR", r.error);
  }
  const avg = (k) => Math.round(res.reduce((a, r) => a + (r.timings?.[k] ?? 0), 0) / res.length);
  console.log(
    `${name.padEnd(8)} visages=${tot.face} personnes=${tot.person} véhicules=${tot.vehicle} plaques=${tot.plate}` +
      ` | PC : visages ${avg("faceMs")} ms, objets ${avg("objectMs")} ms par image | ${res[0].timings?.inferences} inférences`,
  );
  console.log("         " + res.map((r) => `${r.name.replace(".jpg", "")}:${r.counts.face}/${r.counts.person}/${r.counts.vehicle}/${r.counts.plate}`).join(" "));
}
await browser.close();

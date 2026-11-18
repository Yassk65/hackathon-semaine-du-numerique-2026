// Téléchargement des fichiers hors ligne sur réseau lent et instable :
// barre de progression, coupure au milieu, reprise sans retélécharger ce qui est déjà reçu.
// Un petit proxy local bride le débit (~2 Mo/s) et coupe la connexion pendant le WASM (11 Mo).
// Prérequis : `pnpm demo` (preview sur 127.0.0.1:4173). Usage : node e2e/loader.mjs
import { chromium } from "playwright-core";
import http from "node:http";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const TARGET = { host: "127.0.0.1", port: 4173 };
const PORT = 4180;
const RATE = 2 * 1024 * 1024; // octets/s pour /wasm et /models
const OUT = fileURLToPath(new URL("./out/", import.meta.url));
mkdirSync(OUT, { recursive: true });

const hits = {};
let cutDone = false;
const proxy = http.createServer((req, res) => {
  const path = req.url.split("?")[0];
  const heavy = /^\/(wasm|models)\//.test(path);
  if (heavy) hits[path] = (hits[path] ?? 0) + 1;
  const up = http.request({ ...TARGET, path: req.url, method: req.method, headers: { ...req.headers, host: `${TARGET.host}:${TARGET.port}` } }, (r) => {
    res.writeHead(r.statusCode, r.headers);
    if (!heavy) return r.pipe(res);
    let sent = 0;
    const cut = path.endsWith(".wasm") && !cutDone ? 3 * 1024 * 1024 : Infinity;
    r.on("data", (chunk) => {
      r.pause();
      sent += chunk.length;
      if (sent > cut) {
        cutDone = true;
        res.socket?.destroy(); // coupure réseau en plein téléchargement
        r.destroy();
        return;
      }
      res.write(chunk);
      setTimeout(() => r.resume(), (chunk.length / RATE) * 1000);
    });
    r.on("end", () => res.end());
  });
  up.on("error", () => res.destroy());
  req.pipe(up);
});
await new Promise((r) => proxy.listen(PORT, "127.0.0.1", r));

let step = 0;
const ok = (m) => console.log(`✔ ${++step}. ${m}`);
const assert = (c, m) => {
  if (!c) throw new Error(`ÉCHEC : ${m}`);
};

const browser = await chromium.launch({ channel: process.env.E2E_CHROME ? undefined : "chrome", executablePath: process.env.E2E_CHROME, headless: !process.env.E2E_HEADED });
const ctx = await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
try {
  const page = await ctx.newPage();
  await page.goto(`http://127.0.0.1:${PORT}/`);
  const banner = page.getByTestId("offline-progress");
  await banner.waitFor({ timeout: 20_000 });
  const pct = async () => Number((await banner.innerText()).match(/(\d+) %/)?.[1] ?? -1);
  const p1 = await pct();
  await page.waitForTimeout(1500);
  const p2 = await pct();
  await page.screenshot({ path: `${OUT}loader-progression.png` });
  assert(p2 > p1 || p1 > 0, `la progression avance (${p1} % -> ${p2} %)`);
  ok(`Barre de progression visible dès l'écran de connexion (${p1} % -> ${p2} %)`);

  await page.getByText("Mode hors ligne incomplet").waitFor({ timeout: 60_000 });
  const msg = await page.locator(".offline-banner.warn").innerText();
  await page.screenshot({ path: `${OUT}loader-coupure.png` });
  ok(`Coupure pendant le WASM : message clair et bouton de reprise (« ${msg.split("\n").find((l) => l.includes("interrompu"))?.trim()} »)`);

  const before = { ...hits };
  await page.getByRole("button", { name: "Reprendre le téléchargement" }).click();
  await page.getByTestId("offline-progress").waitFor({ timeout: 10_000 });
  await page.getByTestId("offline-progress").waitFor({ state: "detached", timeout: 120_000 });
  const cached = await page.evaluate(async () => (await (await caches.open("laabal-assets-v1")).keys()).length);
  assert(cached === 4, `4 fichiers en cache (${cached})`);
  const js = Object.keys(hits).find((p) => p.endsWith(".js"));
  const wasm = Object.keys(hits).find((p) => p.endsWith(".wasm"));
  assert(hits[js] === before[js], "fichier déjà reçu non retéléchargé");
  assert(hits[wasm] === 2, `WASM repris après la coupure (${hits[wasm]} requêtes)`);
  ok(`Reprise : les fichiers déjà reçus ne sont pas retéléchargés ; 4/4 fichiers en cache (${JSON.stringify(hits)})`);
} catch (e) {
  console.error(e);
  process.exitCode = 1;
} finally {
  await browser.close();
  proxy.close();
}

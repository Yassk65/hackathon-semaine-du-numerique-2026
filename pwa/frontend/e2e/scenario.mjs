// Scénario d'acceptation automatisé (Chrome installé localement, piloté par playwright-core).
// Prérequis : backend lancé avec les agents de démo (python run.py --seed) et
//             frontend construit et servi (pnpm demo -> http://localhost:4173).
// Usage : node e2e/scenario.mjs            (E2E_BASE, E2E_CHROME pour surcharger)
import { chromium } from "playwright-core";
import { mkdirSync } from "node:fs";

const BASE = process.env.E2E_BASE || "http://localhost:4173";
const OUT = new URL("./out/", import.meta.url);
mkdirSync(OUT, { recursive: true });

const USER = process.env.E2E_USER || "agent1";
const PASS = process.env.E2E_PASS || "laabal2026";

let step = 0;
const results = [];
function ok(label) {
  step += 1;
  results.push(`✔ ${step}. ${label}`);
  console.log(`✔ ${step}. ${label}`);
}
async function shot(page, name) {
  await page.screenshot({ path: new URL(`${String(step).padStart(2, "0")}-${name}.png`, OUT).pathname.replace(/^\/(\w:)/, "$1"), fullPage: true });
}
function assert(cond, msg) {
  if (!cond) throw new Error(`ÉCHEC : ${msg}`);
}
/** Évalue `fn` dans la page jusqu'à obtenir une valeur non nulle. */
async function poll(page, fn, timeout = 15_000, arg = undefined) {
  const t0 = Date.now();
  let last;
  while (Date.now() - t0 < timeout) {
    try {
      last = await page.evaluate(fn, arg);
      if (last) return last;
    } catch (e) {
      last = e;
    }
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error(`ÉCHEC : délai dépassé (${String(last)})`);
}

const launchOpts = { headless: process.env.E2E_HEADED ? false : true };
if (process.env.E2E_CHROME) launchOpts.executablePath = process.env.E2E_CHROME;
else launchOpts.channel = "chrome";

const browser = await chromium.launch(launchOpts);
const ctx = await browser.newContext({
  locale: "fr-FR",
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 2,
  hasTouch: true,
  permissions: ["geolocation"],
  geolocation: { latitude: 12.3714, longitude: -1.5197, accuracy: 8 },
});

try {
  // 1. Connexion en ligne
  let page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByRole("heading", { name: "Connexion agent" }).waitFor();
  await page.getByLabel("Identifiant").fill(USER);
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("link", { name: "Signaler", exact: true }).waitFor({ timeout: 15_000 });
  ok(`Connexion en ligne de ${USER}`);
  // Service worker actif = précache terminé (l'installation échoue si un fichier manque).
  const sw = await poll(page, async () => {
    const reg = await navigator.serviceWorker.getRegistration();
    if (!reg?.active) return null;
    const keys = await caches.keys();
    const cache = await caches.open(keys.find((k) => k.includes("precache")));
    const urls = (await cache.keys()).map((r) => new URL(r.url).pathname);
    return { count: urls.length, wasm: urls.some((u) => u.endsWith(".wasm")), models: urls.filter((u) => u.endsWith(".tflite")).length };
  }, 60_000);
  assert(sw.wasm && sw.models === 2, `WASM et modèles précachés (${JSON.stringify(sw)})`);
  ok(`Service worker actif, ${sw.count} fichiers précachés dont WASM et ${sw.models} modèles`);

  // 2. Mode avion, fermeture complète, réouverture, déverrouillage sans réseau
  await ctx.setOffline(true);
  await page.close();
  page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor({ timeout: 15_000 });
  const online = await page.evaluate(() => navigator.onLine);
  assert(online === false, "le navigateur est bien hors ligne");
  await shot(page, "verrouille-hors-ligne");
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Déverrouiller" }).click();
  await page.getByRole("link", { name: "Signaler", exact: true }).waitFor({ timeout: 15_000 });
  await page.getByText("Hors ligne", { exact: true }).first().waitFor();
  ok("Réouverture hors ligne et déverrouillage par mot de passe sans réseau");
  await shot(page, "accueil-hors-ligne");

  // 3. Signalement hors ligne : GPS avec précision affichée
  await page.getByRole("link", { name: "Signaler", exact: true }).click();
  await page.getByText("±8 m").waitFor({ timeout: 15_000 });
  await page.getByText("Position retenue").waitFor({ timeout: 15_000 });
  ok("GPS hors ligne : précision ±8 m affichée, recherche arrêtée (≤ 15 m)");
  await page.getByRole("button", { name: "Dépotoir sauvage" }).click();
  await page.getByRole("button", { name: "Important" }).click();
  await page.getByLabel("Note (facultatif)").fill("Test e2e – derrière le marché");
  await shot(page, "formulaire");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByText("Hors ligne – en attente du réseau").first().waitFor({ timeout: 10_000 });
  const local = await poll(page, async () => {
    const req = indexedDB.open("laabal");
    const dbh = await new Promise((res, rej) => ((req.onsuccess = () => res(req.result)), (req.onerror = rej)));
    const all = await new Promise((res) => {
      const r = dbh.transaction("reports").objectStore("reports").getAll();
      r.onsuccess = () => res(r.result);
    });
    dbh.close();
    return all.length ? all : null;
  });
  const r0 = local[0];
  assert(r0.syncState === "pending" && r0.accuracyM === 8 && r0.positionSource === "gps" && r0.positionStatus === "ok", JSON.stringify(r0));
  assert(typeof r0.positionTimestamp === "number" && r0.positionTimestamp !== null, "positionTimestamp enregistré");
  ok("Signalement enregistré localement, état « en attente » (hors ligne)");
  await shot(page, "liste-hors-ligne");

  // 4. Fermeture / réouverture : le signalement est toujours là
  await page.close();
  page = await ctx.newPage();
  await page.goto(`${BASE}/signalements`);
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Déverrouiller" }).click();
  await page.getByText("Dépotoir sauvage").first().waitFor();
  await page.getByText("Hors ligne – en attente du réseau").first().waitFor();
  ok("Après fermeture/réouverture hors ligne, le signalement est toujours là");
  await page.goto(BASE);
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Déverrouiller" }).click();

  globalThis.__e2e = { ctx, page };
  if (process.env.E2E_STOP_AFTER === "auth") throw "stop";

  // 8. Cinq mauvais mots de passe verrouillent l'écran
  await page.getByRole("button", { name: "Verrouiller" }).click();
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor();
  for (let i = 0; i < 5; i++) {
    await page.getByLabel("Mot de passe").fill(`faux-${i}`);
    await page.getByRole("button", { name: "Déverrouiller" }).click();
    await page.waitForFunction((n) => {
      const t = document.body.innerText;
      return n < 4 ? t.includes("Mot de passe incorrect") : t.includes("Trop d'essais incorrects");
    }, i);
  }
  const disabled = await page.getByLabel("Mot de passe").isDisabled();
  assert(disabled, "champ mot de passe désactivé après 5 échecs");
  await shot(page, "verrouillage-5-echecs");
  ok("5 mauvais mots de passe : écran de déverrouillage verrouillé");
} catch (e) {
  if (e !== "stop") {
    console.error(e);
    process.exitCode = 1;
  }
} finally {
  await browser.close();
}
console.log(`\n${results.length} étape(s) validée(s).`);

// Mise à jour du service worker sans perte de la base locale.
// Prérequis : backend + `vite preview` lancés (voir scenario.mjs). Ce script reconstruit l'app
// pendant le test pour publier une nouvelle version.
// Usage : node e2e/update.mjs
import { chromium } from "playwright-core";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const BASE = process.env.E2E_BASE || "http://localhost:4173";
const FRONT = fileURLToPath(new URL("../", import.meta.url));
const USER = process.env.E2E_USER || "agent2";
const PASS = process.env.E2E_PASS || "laabal2026";

let step = 0;
const ok = (m) => console.log(`✔ ${++step}. ${m}`);
const assert = (c, m) => {
  if (!c) throw new Error(`ÉCHEC : ${m}`);
};
const counts = (page) =>
  page.evaluate(
    () =>
      new Promise((res) => {
        const req = indexedDB.open("laabal");
        req.onsuccess = () => {
          const db = req.result;
          const tx = db.transaction(["reports", "session", "meta"]);
          const out = {};
          let n = 0;
          for (const s of ["reports", "session", "meta"]) {
            const r = tx.objectStore(s).count();
            r.onsuccess = () => {
              out[s] = r.result;
              if (++n === 3) {
                db.close();
                res(out);
              }
            };
          }
        };
      }),
  );

const browser = await chromium.launch({ channel: process.env.E2E_CHROME ? undefined : "chrome", executablePath: process.env.E2E_CHROME, headless: !process.env.E2E_HEADED });
const ctx = await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 844 }, permissions: ["geolocation"], geolocation: { latitude: 12.37, longitude: -1.52, accuracy: 10 } });
try {
  const page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByLabel("Identifiant").fill(USER);
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("link", { name: "Signaler", exact: true }).waitFor({ timeout: 15_000 });
  await page.waitForFunction(async () => !!(await navigator.serviceWorker.getRegistration())?.active, null, { timeout: 60_000 });
  const v1 = await page.getByTestId("app-build").innerText();

  // Un signalement hors ligne, en attente dans IndexedDB
  await ctx.setOffline(true);
  await page.getByRole("link", { name: "Signaler", exact: true }).click();
  await page.getByText("±10 m").waitFor({ timeout: 15_000 });
  await page.getByRole("button", { name: "Caniveau bouché" }).click();
  await page.getByRole("button", { name: "Moyen" }).click();
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByText("Hors ligne – en attente du réseau").first().waitFor();
  const before = await counts(page);
  ok(`Version ${v1.replace("Version ", "")} installée, 1 signalement en attente (${JSON.stringify(before)})`);

  // Nouvelle version publiée pendant que l'agent est sur le terrain
  await new Promise((r) => setTimeout(r, 61_000)); // l'identifiant de build est à la minute
  execSync("pnpm exec vite build", { cwd: FRONT, stdio: "ignore" });
  await ctx.setOffline(false);
  await page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.update());
  await page.getByText("Nouvelle version disponible.").waitFor({ timeout: 30_000 });
  ok("Nouvelle version détectée : bannière « Mettre à jour » (rien n'est interrompu sans accord)");
  await page.getByRole("button", { name: "Mettre à jour" }).click();
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor({ timeout: 30_000 });
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Déverrouiller" }).click();
  // La page rechargée est « Mes signalements » : le signalement en attente y est toujours.
  await page.getByText("Caniveau bouché").first().waitFor();
  await page.getByRole("link", { name: "Retour à l'accueil" }).click();
  await page.getByRole("link", { name: "Signaler", exact: true }).waitFor();
  const v2 = await page.getByTestId("app-build").innerText();
  const after = await counts(page);
  assert(v2 !== v1, `version changée (${v1} -> ${v2})`);
  assert(after.reports === before.reports && after.session === before.session, `base conservée ${JSON.stringify(after)}`);
  ok(`Mise à jour appliquée (${v2.replace("Version ", "")}) : session et signalements conservés (${JSON.stringify(after)})`);
} catch (e) {
  console.error(e);
  process.exitCode = 1;
} finally {
  await browser.close();
}

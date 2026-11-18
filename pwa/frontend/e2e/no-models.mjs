// Cas dégradé : photo prise hors ligne AVANT la fin du téléchargement des modèles.
// Attendu : pas de blocage, message clair, plaques masquées par l'analyse d'image, masque manuel possible.
// Prérequis : backend + `pnpm demo`. Usage : node e2e/no-models.mjs
import { chromium } from "playwright-core";
import { fileURLToPath } from "node:url";

const BASE = process.env.E2E_BASE || "http://localhost:4173";
const FIXTURE = fileURLToPath(new URL("./fixtures/scene.jpg", import.meta.url));
let step = 0;
const ok = (m) => console.log(`✔ ${++step}. ${m}`);
const assert = (c, m) => {
  if (!c) throw new Error(`ÉCHEC : ${m}`);
};

const browser = await chromium.launch({ channel: process.env.E2E_CHROME ? undefined : "chrome", executablePath: process.env.E2E_CHROME, headless: !process.env.E2E_HEADED });
const ctx = await browser.newContext({ locale: "fr-FR", viewport: { width: 390, height: 844 }, permissions: ["geolocation"], geolocation: { latitude: 12.37, longitude: -1.52, accuracy: 10 } });
// Les modèles ne passent jamais : téléchargement bloqué
await ctx.route(/\/(wasm|models)\//, (r) => r.abort("connectionfailed"));
try {
  const page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByLabel("Identifiant").fill("agent2");
  await page.getByLabel("Mot de passe").fill("laabal2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("link", { name: "Signaler", exact: true }).waitFor({ timeout: 15_000 });
  await page.getByText("Mode hors ligne incomplet").waitFor({ timeout: 20_000 });
  ok("Modèles indisponibles : bannière « Mode hors ligne incomplet »");

  await ctx.setOffline(true);
  await page.getByRole("link", { name: "Signaler", exact: true }).click();
  const t0 = Date.now();
  await page.getByLabel("Importer une photo").setInputFiles(FIXTURE);
  await page.getByTestId("blur-summary").waitFor({ timeout: 30_000 });
  const s = page.getByTestId("blur-summary");
  const plates = Number(await s.getAttribute("data-plates"));
  const warn = await page.getByText("Modèles de floutage pas encore téléchargés").count();
  assert(warn === 1, "message « modèles pas encore téléchargés »");
  assert(plates >= 1, `plaque masquée sans MediaPipe (${await s.innerText()})`);
  ok(`Photo hors ligne sans modèles : aperçu en ${Math.round((Date.now() - t0) / 1000)} s, message clair, ${plates} plaque(s) masquée(s)`);

  await page.getByRole("button", { name: "Valider la photo" }).click();
  await page.getByAltText("Photo floutée validée").waitFor();
  await page.getByRole("button", { name: "Autre" }).click();
  await page.getByRole("button", { name: "Faible" }).click();
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByText("Hors ligne – en attente du réseau").first().waitFor();
  ok("Signalement enregistré quand même (photo + masque manuel possible)");
} catch (e) {
  console.error(e);
  process.exitCode = 1;
} finally {
  await browser.close();
}

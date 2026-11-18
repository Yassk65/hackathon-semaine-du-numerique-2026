// 1) Caméra intégrée : l'app reste au premier plan (caméra simulée par Chrome avec scene.jpg).
// 2) Fermeture forcée par Android pendant la galerie : retour sur le signalement en cours, saisie et
//    photo floutée restaurées, sans redemander le mot de passe.
// 3) Fermeture NORMALE de l'app : le mot de passe reste exigé à la réouverture.
// Prérequis : backend + `pnpm demo`. Usage : node e2e/camera-kill.mjs
import { chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const BASE = process.env.E2E_BASE || "http://localhost:4173";
const OUT = fileURLToPath(new URL("./out/", import.meta.url));
const BACKEND = fileURLToPath(new URL("../../backend/", import.meta.url));
const PY = [`${BACKEND}.venv/Scripts/python.exe`, `${BACKEND}.venv/bin/python`].find((p) => existsSync(p)) || "python";
mkdirSync(OUT, { recursive: true });
const Y4M = `${OUT}scene.y4m`;
if (!existsSync(Y4M)) execFileSync(PY, [fileURLToPath(new URL("./fixtures/make_y4m.py", import.meta.url)), Y4M]);

let step = 0;
const ok = (m) => console.log(`✔ ${++step}. ${m}`);
const assert = (c, m) => {
  if (!c) throw new Error(`ÉCHEC : ${m}`);
};

const browser = await chromium.launch({
  channel: process.env.E2E_CHROME ? undefined : "chrome",
  executablePath: process.env.E2E_CHROME,
  headless: !process.env.E2E_HEADED,
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", `--use-file-for-fake-video-capture=${Y4M}`],
});
const ctx = await browser.newContext({
  locale: "fr-FR",
  viewport: { width: 390, height: 844 },
  hasTouch: true,
  permissions: ["geolocation", "camera"],
  geolocation: { latitude: 12.3714, longitude: -1.5197, accuracy: 9 },
});
try {
  let page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByLabel("Identifiant").fill("agent2");
  await page.getByLabel("Mot de passe").fill("laabal2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByTestId("offline-ready").waitFor({ timeout: 90_000 });

  // 1. Caméra intégrée
  await page.getByRole("link", { name: "Signaler", exact: true }).click();
  await page.getByRole("button", { name: "Caniveau bouché" }).click();
  await page.getByRole("button", { name: "Important" }).click();
  await page.getByLabel("Note (facultatif)").fill("Test reprise après fermeture");
  await page.getByRole("button", { name: /Prendre une photo/ }).click();
  await page.getByRole("dialog", { name: "Appareil photo" }).waitFor();
  const shutter = page.getByRole("button", { name: "Prendre la photo" });
  await page.waitForFunction(() => {
    const v = document.querySelector(".camera-video");
    return v && v.videoWidth > 0;
  }, null, { timeout: 15_000 });
  await page.screenshot({ path: `${OUT}camera-viseur.png` });
  const visibleBefore = await page.evaluate(() => document.visibilityState);
  await shutter.click();
  const summary = page.getByTestId("blur-summary");
  await summary.waitFor({ timeout: 60_000 });
  const faces = Number(await summary.getAttribute("data-faces"));
  const vehicles = Number(await summary.getAttribute("data-vehicles"));
  const tracks = await page.evaluate(() => document.querySelectorAll("video").length);
  assert(visibleBefore === "visible", "l'app reste au premier plan pendant la prise de vue");
  assert(faces >= 1 && vehicles >= 1, `visage et véhicule masqués (${await summary.innerText()})`);
  assert(tracks === 0, "caméra fermée après la photo");
  await page.getByRole("button", { name: "Valider la photo" }).click();
  await page.getByAltText("Photo floutée validée").waitFor();
  ok(`Caméra intégrée : photo prise sans quitter l'app, ${faces} visage(s) et ${vehicles} véhicule(s) masqués, caméra libérée`);

  // 2. Galerie ouverte, puis Android ferme l'app (on ferme l'onglet sans prévenir)
  const chooser = page.waitForEvent("filechooser");
  await page.getByText("🖼️ Importer").first().click();
  await chooser; // sélecteur ouvert : l'app passe en arrière-plan…
  await page.waitForTimeout(800); // laisse le brouillon s'écrire
  await page.close({ runBeforeUnload: false }); // …et Android la tue
  page = await ctx.newPage();
  await page.goto(BASE); // l'agent revient : Android relance l'app
  await page.getByTestId("draft-restored").waitFor({ timeout: 15_000 });
  const locked = await page.getByRole("heading", { name: "Application verrouillée" }).count();
  assert(locked === 0, "pas de mot de passe redemandé après la fermeture forcée");
  assert(new URL(page.url()).pathname === "/signaler", `retour sur le signalement (${page.url()})`);
  assert((await page.getByRole("button", { name: "Caniveau bouché" }).getAttribute("aria-pressed")) === "true", "catégorie restaurée");
  assert((await page.getByRole("button", { name: "Important" }).getAttribute("aria-pressed")) === "true", "volume restauré");
  assert((await page.getByLabel("Note (facultatif)").inputValue()) === "Test reprise après fermeture", "note restaurée");
  await page.getByAltText("Photo floutée validée").waitFor();
  await page.getByText("±9 m").waitFor({ timeout: 15_000 });
  await page.screenshot({ path: `${OUT}reprise-apres-fermeture.png`, fullPage: true });
  ok("Fermeture forcée pendant la galerie : retour direct au signalement, saisie + photo floutée + GPS restaurés, sans mot de passe");

  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByText("Caniveau bouché").first().waitFor();
  const draft = await page.evaluate(
    () =>
      new Promise((res) => {
        const r = indexedDB.open("laabal");
        r.onsuccess = () => {
          const g = r.result.transaction("meta").objectStore("meta").get("draft");
          g.onsuccess = () => res(g.result ?? null);
        };
      }),
  );
  assert(draft === null, "brouillon effacé après enregistrement");
  ok("Enregistrement : brouillon effacé");

  // 3. Fermeture normale : mot de passe exigé
  await page.close();
  page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor({ timeout: 15_000 });
  ok("Fermeture normale puis réouverture : mot de passe toujours exigé");
} catch (e) {
  console.error(e);
  process.exitCode = 1;
} finally {
  await browser.close();
}

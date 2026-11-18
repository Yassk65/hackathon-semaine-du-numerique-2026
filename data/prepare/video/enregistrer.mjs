// Enregistrement automatique des écrans de la vidéo de démonstration (docs/video/narration.json).
//
// Prérequis (base propre) : plateforme :8000, tableau de bord :5173, backend PWA :8001, PWA :4173.
//   node data/prepare/video/enregistrer.mjs            (VIDEO_HEADED=1 pour voir le navigateur)
// Sorties : livrables/video/brut/{pwa,dashboard}.mp4 (capture CDP + ffmpeg), marqueurs.json (début/fin de chaque segment,
//           en secondes depuis le début de chaque vidéo), livrables/video/captures/*.png (pour le rapport).
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const RACINE = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");
const require = createRequire(join(RACINE, "pwa/frontend/package.json"));
const { chromium } = require("playwright-core");

const DASH = process.env.VIDEO_DASH || "http://127.0.0.1:5173";
const PWA = process.env.VIDEO_PWA || "http://127.0.0.1:4173";
const API = process.env.VIDEO_API || "http://127.0.0.1:8000";
const SORTIE = join(RACINE, "livrables/video");
const BRUT = join(SORTIE, "brut");
const CAPTURES = join(SORTIE, "captures");
const PHOTO = join(RACINE, "pwa/frontend/e2e/fixtures/scene.jpg");
for (const d of [BRUT, CAPTURES]) mkdirSync(d, { recursive: true });

const narration = JSON.parse(readFileSync(join(RACINE, "docs/video/narration.json"), "utf8"));
const cible = Object.fromEntries(narration.segments.map((s) => [s.id, s.duree_s]));
const marqueurs = {};
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

function horloge() {
  const t0 = Date.now();
  return () => (Date.now() - t0) / 1000;
}

/** Exécute une étape sans faire échouer tout l'enregistrement (on garde l'écran tel quel). */
async function essayer(nom, fn) {
  try {
    await fn();
  } catch (e) {
    console.warn(`  ⚠ ${nom} : ${String(e.message ?? e).split("\n")[0]}`);
  }
}

async function segment(id, t, fn) {
  const debut = t();
  console.log(`▶ ${id}`);
  await fn();
  // Au moins la durée cible à l'écran (le montage accélère si c'est plus long).
  const reste = cible[id] - (t() - debut);
  if (reste > 0) await pause(reste * 1000);
  marqueurs[id] = { debut: +debut.toFixed(2), fin: +t().toFixed(2) };
}

/** Capture CDP (Page.startScreencast) : chaque image reçue est horodatée, puis le ffmpeg du système
 *  assemble une vidéo à cadence fixe (30 i/s) qui respecte ces horodatages. */
async function filmer(page, nom) {
  const dossier = join(BRUT, nom);
  rmSync(dossier, { recursive: true, force: true });
  mkdirSync(dossier, { recursive: true });
  const images = [];
  const cdp = await page.context().newCDPSession(page);
  const t0 = Date.now();
  cdp.on("Page.screencastFrame", async ({ data, sessionId }) => {
    const fichier = `${String(images.length).padStart(6, "0")}.jpg`;
    writeFileSync(join(dossier, fichier), Buffer.from(data, "base64"));
    images.push({ fichier, t: Date.now() - t0 }); // heure d'arrivée : robuste quelle que soit l'horloge CDP
    try { await cdp.send("Page.screencastFrameAck", { sessionId }); } catch { /* page fermée */ }
  });
  const vue = page.viewportSize();
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 82, maxWidth: vue.width, maxHeight: vue.height,
    everyNthFrame: 1 });
  return {
    t: () => (Date.now() - t0) / 1000,
    async finir(ctx) {
      const fin = (Date.now() - t0) / 1000;
      try { await cdp.send("Page.stopScreencast"); } catch { /* déjà arrêté */ }
      await ctx.close();
      if (!images.length) throw new Error(`aucune image capturée pour ${nom}`);
      // Image 0 affichée dès t = 0 ; chaque image dure jusqu'à la suivante.
      images[0].t = 0;
      const lignes = ["ffconcat version 1.0"];
      images.forEach((im, i) => {
        const suivante = i + 1 < images.length ? images[i + 1].t / 1000 : fin;
        lignes.push(`file '${im.fichier}'`, `duration ${Math.max(suivante - im.t / 1000, 0.001).toFixed(3)}`);
      });
      lignes.push(`file '${images.at(-1).fichier}'`);
      writeFileSync(join(dossier, "liste.ffconcat"), lignes.join("\n"));
      const dest = join(BRUT, `${nom}.mp4`);
      execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "liste.ffconcat",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", dest], { cwd: dossier, stdio: "inherit" });
      console.log(`  ${nom} : ${images.length} images, ${fin.toFixed(1)} s → ${dest}`);
      return dest;
    },
  };
}
const lancement = { headless: !process.env.VIDEO_HEADED };
if (process.env.VIDEO_CHROME) lancement.executablePath = process.env.VIDEO_CHROME;
else lancement.channel = "chrome";
const navigateur = await chromium.launch(lancement);

// ------------------------------------------------------------------------------------------ PWA
async function enregistrerPwa() {
  const ctx = await navigateur.newContext({
    locale: "fr-FR", viewport: { width: 390, height: 780 }, deviceScaleFactor: 1, hasTouch: true,
    permissions: ["geolocation"], geolocation: { latitude: 12.3714, longitude: -1.5197, accuracy: 8 },
  });
  let page = await ctx.newPage();
  const capture = await filmer(page, "pwa");
  const t = capture.t;
  // Préparation (coupée au montage) : connexion en ligne et mise en cache des modèles de floutage.
  await page.goto(PWA);
  await page.getByRole("heading", { name: "Connexion agent" }).waitFor({ timeout: 30_000 });
  await page.getByLabel("Identifiant").fill("agent1");
  await page.getByLabel("Mot de passe").fill("laabal2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByTestId("offline-ready").waitFor({ timeout: 120_000 });
  await ctx.setOffline(true);

  await segment("02_pwa", t, async () => {
    await page.getByRole("link", { name: "Signaler", exact: true }).click();
    await essayer("gps", () => page.getByText("Position retenue").waitFor({ timeout: 20_000 }));
    await page.getByLabel("Appareil photo du téléphone").setInputFiles(PHOTO);
    await page.getByTestId("blur-summary").waitFor({ timeout: 60_000 });
    await page.locator(".photo-stage canvas").scrollIntoViewIfNeeded();
    await pause(2500);
    await page.screenshot({ path: join(CAPTURES, "pwa-floutage.png") });
    await essayer("valider", () => page.getByRole("button", { name: "Valider la photo" }).click());
    await essayer("categorie", () => page.getByRole("button", { name: "Dépotoir sauvage" }).click());
    await essayer("volume", () => page.getByRole("button", { name: "Important" }).click());
    await essayer("note", () => page.getByLabel("Note (facultatif)").fill("Derrière le marché, au bord du caniveau"));
    await pause(1200);
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await essayer("attente", () => page.getByText("Hors ligne – en attente du réseau").first().waitFor({ timeout: 10_000 }));
    await pause(2500);
    await page.screenshot({ path: join(CAPTURES, "pwa-en-attente.png") });
    await ctx.setOffline(false);
    await essayer("envoi", () => page.getByText(/Envoyé|Reçu|À vérifier/).first().waitFor({ timeout: 25_000 }));
    await pause(2000);
  });
  return capture.finir(ctx);
}

// ------------------------------------------------------------------------------- tableau de bord
async function jetonAdmin() {
  const comptes = readFileSync(join(RACINE, "data/comptes_demo.txt"), "utf8").split(/\r?\n/);
  const ligne = comptes.find((l) => /^admin\s/.test(l));
  if (!ligne) throw new Error("compte admin absent de data/comptes_demo.txt");
  const motDePasse = ligne.trim().split(/\s+/)[2];
  const r = await fetch(`${API}/api/auth/connexion`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ identifiant: "admin", mot_de_passe: motDePasse }),
  });
  if (!r.ok) throw new Error(`connexion admin : HTTP ${r.status}`);
  return (await r.json()).jeton;
}

async function attendreRecalcul(page, delai = 90_000) {
  // Le panneau affiche un message pendant le calcul ; on attend qu'il disparaisse, puis les contrôles.
  await pause(1500);
  const fin = Date.now() + delai;
  while (Date.now() < fin) {
    const occupe = await page.locator('[aria-busy="true"]').count();
    const texte = await page.locator("body").innerText();
    if (!occupe && !/Recalcul en cours|Calcul en cours|Calcul du plan/.test(texte)) return;
    await pause(700);
  }
}

async function enregistrerDashboard() {
  const jeton = await jetonAdmin();
  const ctx = await navigateur.newContext({
    locale: "fr-FR", viewport: { width: 1600, height: 900 }, deviceScaleFactor: 1,
  });
  await ctx.addInitScript((j) => sessionStorage.setItem("ouaga.session.v1", j), jeton);
  const page = await ctx.newPage();
  const capture = await filmer(page, "dashboard");
  const t = capture.t;
  await page.goto(`${DASH}/#carte`);
  await page.locator("canvas.maplibregl-canvas").first().waitFor({ timeout: 60_000 });
  await pause(4000);

  await segment("03_carte", t, async () => {
    await pause(3000);
    await page.screenshot({ path: join(CAPTURES, "carte-depots.png") });
    await essayer("zoom", () => page.mouse.wheel(0, -300));
    await pause(2000);
  });

  await segment("04_laabal", t, async () => {
    await page.goto(`${DASH}/#file-laabal`);
    await page.getByRole("heading", { name: "Vérifier les signalements" }).waitFor({ timeout: 30_000 });
    await pause(2500);
    await essayer("suspects", () => page.getByRole("button", { name: "Suspects" }).click());
    await pause(3000);
    await page.screenshot({ path: join(CAPTURES, "file-laabal.png") });
    await essayer("tous", () => page.getByRole("button", { name: /^À vérifier/ }).click());
    await pause(1500);
  });

  await segment("05_plan", t, async () => {
    await page.goto(`${DASH}/#tournees`);
    await page.locator("canvas.maplibregl-canvas").first().waitFor({ timeout: 30_000 });
    await pause(3500);
    await page.screenshot({ path: join(CAPTURES, "tournees.png") });
    await essayer("options", () => page.getByRole("button", { name: "Options de carte" }).click());
    await pause(1500);
    await essayer("controles", () => page.getByRole("heading", { name: "Contrôles de cohérence" }).scrollIntoViewIfNeeded());
    await pause(3000);
    await page.screenshot({ path: join(CAPTURES, "controles-reference.png") });
  });

  await segment("06_epreuve", t, async () => {
    await essayer("flotte", () => page.getByRole("heading", { name: "Événements en direct" }).scrollIntoViewIfNeeded());
    await pause(1000);
    for (let i = 0; i < 5; i++) {
      await essayer("panne", () => page.getByRole("button", { name: "Un Benne tasseuse de plus en panne" }).click());
      await pause(250);
    }
    await essayer("pluies", () => page.getByRole("button", { name: "Saison des pluies" }).click());
    await pause(800);
    await essayer("quartier", async () => {
      await page.getByRole("button", { name: "Dessiner un quartier sur la carte" }).click();
      const carte = await page.locator("canvas.maplibregl-canvas").first().boundingBox();
      const cx = carte.x + carte.width * 0.66, cy = carte.y + carte.height * 0.40;
      for (const [dx, dy] of [[0, 0], [90, 0], [90, 70], [0, 70]]) {
        await page.mouse.click(cx + dx, cy + dy);
        await pause(350);
      }
      await page.getByRole("button", { name: "Ajouter le quartier" }).click();
    });
    await attendreRecalcul(page);
    await pause(1500);
    await essayer("controles", () => page.getByRole("heading", { name: "Contrôles de cohérence" }).scrollIntoViewIfNeeded());
    await pause(2500);
    await page.screenshot({ path: join(CAPTURES, "controles-crise.png") });
    await essayer("non-servis", () => page.getByRole("heading", { name: /Besoins non servis/ }).scrollIntoViewIfNeeded());
    await pause(3000);
    await page.screenshot({ path: join(CAPTURES, "non-servis-crise.png") });
  });

  await segment("07_simulation", t, async () => {
    await page.goto(`${DASH}/#simulation`);
    await essayer("lancer", async () => {
      await page.getByRole("button", { name: "Lancer la simulation" }).click();
      await page.getByRole("button", { name: "Lancer la simulation" }).waitFor({ timeout: 60_000 });
    });
    await pause(2500);
    await page.screenshot({ path: join(CAPTURES, "simulation.png"), fullPage: false });
    await essayer("defiler", () => page.mouse.wheel(0, 500));
    await pause(2500);
  });

  await segment("08_fin", t, async () => {
    await page.goto(`${API}/api/export/inventaire`);
    await pause(3500);
    await page.screenshot({ path: join(CAPTURES, "inventaire-jeu-ouvert.png") });
    await page.goto(`${API}/api/export/datapackage.json`);
    await pause(3000);
  });
  return capture.finir(ctx);
}

try {
  if (process.env.VIDEO_SANS_PWA !== "1") await enregistrerPwa();
  // Le pont ramène le signalement de la PWA dans la file Laabal en ~10 s.
  await pause(12_000);
  await enregistrerDashboard();
} finally {
  await navigateur.close();
}
writeFileSync(join(BRUT, "marqueurs.json"), JSON.stringify(marqueurs, null, 2));
console.log("Marqueurs :", marqueurs);
console.log("Vidéos brutes :", readdirSync(BRUT).filter((f) => f.endsWith(".mp4")).join(", "));
if (!existsSync(join(BRUT, "dashboard.mp4"))) process.exitCode = 1;

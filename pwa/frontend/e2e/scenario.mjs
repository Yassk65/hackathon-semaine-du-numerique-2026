// Scénario d'acceptation automatisé (Chrome installé localement, piloté par playwright-core).
// Prérequis : backend lancé avec les agents de démo (python run.py --seed) et
//             frontend construit et servi (pnpm demo -> http://localhost:4173).
// Usage : node e2e/scenario.mjs      (variables : E2E_BASE, E2E_CHROME, E2E_HEADED=1, E2E_PYTHON)
import { chromium } from "playwright-core";
import { execFileSync } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const BASE = process.env.E2E_BASE || "http://localhost:4173";
const OUT = fileURLToPath(new URL("./out/", import.meta.url));
const BACKEND = fileURLToPath(new URL("../../backend/", import.meta.url));
const FIXTURE = fileURLToPath(new URL("./fixtures/scene.jpg", import.meta.url));
const PYTHON =
  process.env.E2E_PYTHON ||
  [`${BACKEND}.venv/Scripts/python.exe`, `${BACKEND}.venv/bin/python`].find((p) => existsSync(p)) ||
  "python";
mkdirSync(OUT, { recursive: true });

const USER = process.env.E2E_USER || "agent1";
const PASS = process.env.E2E_PASS || "laabal2026";

let step = 0;
function ok(label) {
  step += 1;
  console.log(`✔ ${step}. ${label}`);
}
async function shot(page, name) {
  await page.screenshot({ path: `${OUT}${String(step).padStart(2, "0")}-${name}.png`, fullPage: true });
}
function assert(cond, msg) {
  if (!cond) throw new Error(`ÉCHEC : ${msg}`);
}
/** Ce que le serveur a stocké (lecture directe de la base SQLite par le script backend). */
function inspect(id) {
  return JSON.parse(execFileSync(PYTHON, ["scripts/inspect_report.py", id], { cwd: BACKEND, encoding: "utf8" }));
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

// Accès brut à IndexedDB depuis la page (inspection comme dans les DevTools).
function idbHelpers() {
  const open = () =>
    new Promise((res, rej) => {
      const req = indexedDB.open("laabal");
      req.onsuccess = () => res(req.result);
      req.onerror = () => rej(req.error);
    });
  const run = async (store, mode, fn) => {
    const db = await open();
    try {
      return await new Promise((res, rej) => {
        const tx = db.transaction(store, mode);
        const out = fn(tx.objectStore(store));
        tx.oncomplete = () => res(out.result);
        tx.onerror = () => rej(tx.error);
      });
    } finally {
      db.close();
    }
  };
  window.__idb = {
    get: (store, key) => run(store, "readonly", (s) => s.get(key)),
    all: (store) => run(store, "readonly", (s) => s.getAll()),
    patch: async (store, key, patch) => {
      const cur = await run(store, "readonly", (s) => s.get(key));
      return run(store, "readwrite", (s) => s.put({ ...cur, ...patch }));
    },
    put: (store, value) => run(store, "readwrite", (s) => s.put(value)),
  };
}
const idbGet = (page, store, key) => page.evaluate(([s, k]) => window.__idb.get(s, k), [store, key]);
const idbAll = (page, store) => page.evaluate((s) => window.__idb.all(s), store);
const idbPatch = (page, store, key, patch) => page.evaluate(([s, k, p]) => window.__idb.patch(s, k, p), [store, key, patch]);
const waitState = (page, id, state, timeout = 20_000) =>
  poll(
    page,
    async ([id, state]) => {
      const r = await window.__idb.get("reports", id);
      return r && r.syncState === state ? r : null;
    },
    timeout,
    [id, state],
  );

async function unlock(page) {
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor({ timeout: 15_000 });
  await page.getByLabel("Mot de passe").fill(PASS);
  await page.getByRole("button", { name: "Déverrouiller" }).click();
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor({ state: "detached", timeout: 15_000 });
}

const launchOpts = { headless: !process.env.E2E_HEADED };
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
await ctx.addInitScript(idbHelpers);

// Toutes les requêtes réseau émises par l'app (pour vérifier que l'original ne part jamais).
const uploads = [];
ctx.on("request", (req) => {
  if (!req.url().includes("/api/")) return;
  const body = req.postDataBuffer(); // null pour un corps Blob (photo) : on s'appuie alors sur l'en-tête
  uploads.push({
    url: req.url(),
    method: req.method(),
    size: body?.length ?? 0,
    sha256: body ? createHash("sha256").update(body).digest("hex") : null,
    photoSha256: req.headers()["x-photo-sha256"] ?? null,
  });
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
  const sess = await idbGet(page, "session", "current");
  assert(sess.pwIterations >= 100_000 && !JSON.stringify(sess).includes(PASS), "vérificateur PBKDF2, mot de passe non stocké");
  ok(`Connexion en ligne de ${USER} (PBKDF2 ${sess.pwIterations} itérations, mot de passe non stocké)`);

  // App shell précaché par le service worker + fichiers de floutage dans leur cache dédié.
  await page.getByTestId("offline-ready").waitFor({ timeout: 90_000 });
  const sw = await poll(
    page,
    async () => {
      const reg = await navigator.serviceWorker.getRegistration();
      if (!reg?.active || !navigator.serviceWorker.controller) return null;
      const keys = await caches.keys();
      const shell = await caches.open(keys.find((k) => k.includes("precache")));
      const assets = await caches.open("laabal-assets-v1");
      const urls = (await assets.keys()).map((r) => new URL(r.url).pathname);
      return {
        shell: (await shell.keys()).length,
        wasm: urls.some((u) => u.endsWith(".wasm")),
        models: urls.filter((u) => u.endsWith(".tflite")).length,
      };
    },
    60_000,
  );
  assert(sw.wasm && sw.models === 2, `WASM et modèles en cache (${JSON.stringify(sw)})`);
  ok(`« Prêt hors ligne » : ${sw.shell} fichiers d'app précachés + WASM et ${sw.models} modèles en cache`);

  // 2. Mode avion, fermeture complète, réouverture, déverrouillage sans réseau
  await ctx.setOffline(true);
  await page.close();
  page = await ctx.newPage();
  await page.goto(BASE);
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor({ timeout: 15_000 });
  assert((await page.evaluate(() => navigator.onLine)) === false, "le navigateur est bien hors ligne");
  await shot(page, "verrouille-hors-ligne");
  await unlock(page);
  await page.getByText("Hors ligne", { exact: true }).first().waitFor();
  ok("Mode avion, réouverture : déverrouillage par mot de passe sans réseau");
  await shot(page, "accueil-hors-ligne");

  // 3. Signalement hors ligne : GPS avec précision affichée
  await page.getByRole("link", { name: "Signaler", exact: true }).click();
  await page.getByText("±8 m").waitFor({ timeout: 15_000 });
  await page.getByText("Position retenue").waitFor({ timeout: 15_000 });
  ok("GPS hors ligne : précision ±8 m affichée, recherche arrêtée (≤ 15 m)");

  if (process.env.E2E_PHOTO !== "0") {
    assert((await page.getByLabel("Appareil photo du téléphone").count()) === 1, "champ photo présent");
    assert((await page.getByRole("button", { name: /Prendre une photo/ }).count()) === 1, "bouton caméra intégrée présent");
    // Import depuis la galerie : même floutage, avertissement « photo importée », puis abandon
    await page.getByLabel("Importer une photo").setInputFiles(FIXTURE);
    await page.getByTestId("blur-summary").waitFor({ timeout: 60_000 });
    await page.getByText("Photo importée : vérifiez").waitFor();
    assert(Number(await page.getByTestId("blur-summary").getAttribute("data-faces")) >= 1, "import : visage masqué");
    await page.getByRole("button", { name: "Sans photo" }).click();
    ok("Import d'une photo de la galerie : floutage identique, avertissement affiché");

    // Photo via l'appareil photo du téléphone (repli) : fichier avec EXIF ; la caméra intégrée est
    // testée par e2e/camera-kill.mjs.
    await page.getByLabel("Appareil photo du téléphone").setInputFiles(FIXTURE);
    const summary = page.getByTestId("blur-summary");
    await summary.waitFor({ timeout: 60_000 });
    const info = await summary.innerText();
    const n = async (attr) => Number(await summary.getAttribute(attr));
    await shot(page, "apercu-floutage");
    assert(!(await page.getByText("Détection automatique indisponible").count()), "détection MediaPipe hors ligne");
    assert((await n("data-faces")) >= 1, `visage détecté et masqué (${info})`);
    assert((await n("data-vehicles")) >= 1, `véhicule détecté et masqué (${info})`);
    // Aperçu modifiable : ajouter une zone au doigt
    await page.locator(".photo-stage canvas").scrollIntoViewIfNeeded();
    const box = await page.locator(".photo-stage canvas").boundingBox();
    // Au centre du canvas (le haut peut être sous la barre de titre fixe)
    const cx = box.x + box.width * 0.55;
    const cy = box.y + box.height * 0.45;
    await page.mouse.move(cx, cy);
    await page.mouse.down();
    await page.mouse.move(cx + 70, cy + 50, { steps: 5 });
    await page.mouse.up();
    await page.getByText(/1 zone manuelle/).waitFor();
    await page.getByRole("button", { name: "Valider la photo" }).click();
    await page.getByAltText("Photo floutée validée").waitFor();
    ok(`Photo floutée hors ligne (${info.replace(/\s+/g, " ")}) + 1 zone manuelle, aperçu validé`);
  }

  await page.getByRole("button", { name: "Dépotoir sauvage" }).click();
  await page.getByRole("button", { name: "Important" }).click();
  await page.getByLabel("Note (facultatif)").fill("Test e2e – derrière le marché");
  await shot(page, "formulaire");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.getByText("Hors ligne – en attente du réseau").first().waitFor({ timeout: 10_000 });
  const r0 = (await idbAll(page, "reports")).sort((a, b) => b.createdAt - a.createdAt)[0];
  assert(r0.syncState === "pending" && r0.accuracyM === 8 && r0.positionSource === "gps" && r0.positionStatus === "ok", JSON.stringify(r0));
  assert(typeof r0.positionTimestamp === "number", "positionTimestamp enregistré");
  ok("Signalement enregistré localement, état « en attente » (hors ligne)");
  await shot(page, "liste-hors-ligne");

  // 4. Fermeture / réouverture : le signalement est toujours là
  await page.close();
  page = await ctx.newPage();
  await page.goto(`${BASE}/signalements`);
  await unlock(page);
  await page.getByText("Dépotoir sauvage").first().waitFor();
  await page.getByText("Hors ligne – en attente du réseau").first().waitFor();
  ok("Après fermeture/réouverture hors ligne, le signalement est toujours là");

  // 7a. L'original n'est dans aucune table IndexedDB
  if (r0.photoId) {
    const photos = await idbAll(page, "photos");
    assert(photos.length === 1 && photos[0].reportId === r0.id, "une seule photo locale, liée au rapport");
    const p = photos[0];
    const head = await page.evaluate(async (id) => {
      const ph = await window.__idb.get("photos", id);
      const b = new Uint8Array(await ph.blob.arrayBuffer());
      const hex = [...new Uint8Array(await crypto.subtle.digest("SHA-256", b))].map((x) => x.toString(16).padStart(2, "0")).join("");
      // Recherche d'un segment APP1 « Exif » avant les données image
      let exif = false;
      for (let i = 2; i + 4 < b.length && b[i] === 0xff && b[i + 1] !== 0xda; ) {
        if (b[i + 1] === 0xe1 && String.fromCharCode(...b.slice(i + 4, i + 8)) === "Exif") exif = true;
        i += 2 + ((b[i + 2] << 8) | b[i + 3]);
      }
      return { size: b.length, hex, exif, w: ph.width, h: ph.height, mime: ph.blob.type };
    }, p.id);
    assert(head.hex === p.sha256 && head.hex === r0.photoSha256, "SHA-256 du blob = empreinte stockée");
    assert(!head.exif && head.mime === "image/jpeg" && Math.max(head.w, head.h) <= 1280, `blob JPEG sans EXIF ≤ 1280 px (${JSON.stringify(head)})`);
    const stores = await page.evaluate(async () => {
      const out = {};
      for (const s of ["session", "reports", "photos", "syncLog", "meta"]) out[s] = (await window.__idb.all(s)).length;
      return out;
    });
    assert(stores.photos === 1, `aucune autre image stockée (${JSON.stringify(stores)})`);
    ok(`IndexedDB : seule la photo floutée (${head.w}×${head.h}, ${Math.round(head.size / 1024)} Ko, sans EXIF) est stockée`);
  }

  // 5. Retour du réseau : synchro automatique -> « Synchronisé »
  await ctx.setOffline(false);
  await page.getByText("Synchronisé", { exact: true }).first().waitFor({ timeout: 30_000 });
  ok("Retour du réseau : synchro automatique, état « Synchronisé »");
  await shot(page, "liste-synchronise");
  let server = inspect(r0.id);
  assert(server.rows_with_this_id === 1, "une ligne côté serveur");

  // 5bis. Rejouer la synchro 3 fois (accusé de réception « perdu ») : toujours une seule ligne
  for (let i = 0; i < 3; i++) {
    await idbPatch(page, "reports", r0.id, { syncState: "pending", reportSent: false, photoSent: false });
    await page.goto(`${BASE}/`); // l'ouverture de l'app relance la synchro
    await unlock(page);
    await waitState(page, r0.id, "synced");
  }
  server = inspect(r0.id);
  assert(server.rows_with_this_id === 1, `rejouée 3 fois : ${server.rows_with_this_id} ligne(s)`);
  ok("Synchro rejouée 3 fois : une seule ligne côté serveur");

  // 5ter. Coupure réseau au milieu : le serveur reçoit la requête mais la réponse est perdue
  await idbPatch(page, "reports", r0.id, { syncState: "pending", reportSent: false, photoSent: false });
  let cut = 0;
  await page.route("**/api/reports", async (route) => {
    if (route.request().method() === "POST" && cut === 0) {
      cut += 1;
      await route.fetch(); // la requête atteint le serveur…
      return route.abort("connectionreset"); // …mais la réponse n'arrive jamais
    }
    return route.continue();
  });
  await page.goto(`${BASE}/`);
  await unlock(page);
  const failed = await waitState(page, r0.id, "error");
  await page.unroute("**/api/reports");
  await page.getByRole("button", { name: "Envoyer maintenant" }).click();
  await waitState(page, r0.id, "synced");
  server = inspect(r0.id);
  assert(cut === 1 && server.rows_with_this_id === 1, `coupure au milieu : ${server.rows_with_this_id} ligne(s)`);
  ok(`Coupure réseau pendant l'envoi (« ${failed.lastError} ») puis nouvel essai : toujours une seule ligne`);

  // 6. Côté serveur : identité du jeton, appareil, deux dates, position et précision, photo sans EXIF
  const session = await idbGet(page, "session", "current");
  const deviceId = (await idbGet(page, "meta", "deviceId")).value;
  assert(server.agent_id === session.agentId && server.agent_username === USER, "agent_id issu du jeton");
  assert(server.device_id === deviceId, "device_id de l'appareil");
  assert(server.created_at_client === r0.createdAt && server.received_at > r0.createdAt, "createdAt client et receivedAt distincts");
  assert(server.position_timestamp === r0.positionTimestamp, "horodatage GPS conservé");
  assert(server.lat === r0.lat && server.lon === r0.lon && server.accuracy_m === 8, "position et précision");
  ok(`Serveur : agent ${server.agent_username}, appareil, dates client/serveur, position ±${server.accuracy_m} m`);
  if (r0.photoId) {
    const ph = server.photo;
    assert(ph && ph.exif_tags === 0 && !ph.app_segments.some((s) => s.includes("EXIF") || s.includes("XMP")), `photo serveur sans EXIF ${JSON.stringify(ph)}`);
    assert(server.photo_sha256 === r0.photoSha256, "empreinte de la photo conservée");
    const local = await idbAll(page, "photos");
    assert(local.length === 0, "blob local supprimé après synchro");
    ok(`Serveur : photo floutée ${ph.size.join("×")} sans EXIF (segments : ${ph.app_segments.join(", ") || "aucun"}), blob local supprimé`);

    // 7b. Aucune requête réseau ne transporte autre chose que la photo floutée
    const puts = uploads.filter((u) => u.method === "PUT");
    if (process.env.E2E_DEBUG) console.log(JSON.stringify(puts, null, 1));
    assert(puts.length >= 1, "photo envoyée");
    // Le serveur refuse tout corps dont le SHA-256 diffère de X-Photo-Sha256 : un PUT accepté avec
    // l'empreinte de la photo floutée prouve que ce sont exactement ces octets qui ont circulé.
    assert(
      puts.every((u) => u.url.endsWith(`/api/reports/${r0.id}/photo`) && u.photoSha256 === r0.photoSha256),
      "chaque PUT porte l'empreinte de la photo floutée",
    );
    const original = createHash("sha256").update(readFileSync(FIXTURE)).digest("hex");
    assert(original !== r0.photoSha256, "la photo envoyée diffère de l'original");
    assert(!uploads.some((u) => u.sha256 === original || u.photoSha256 === original), "l'original n'est jamais envoyé");
    const bulky = uploads.filter((u) => u.method !== "PUT" && u.size > 4096);
    assert(bulky.length === 0, `aucune autre requête volumineuse (${JSON.stringify(bulky)})`);
    ok(`Réseau : ${uploads.length} requêtes /api ; seul envoi d'image = photo floutée (empreinte vérifiée par le serveur), original jamais envoyé`);
  }

  // Bonus : Background Sync. Un rapport en attente part depuis le service worker, app fermée.
  if (process.env.E2E_BGSYNC !== "0") {
    const id = randomUUID();
    const now = Date.now();
    await page.evaluate(
      ([id, now, agentId, agentName, deviceId]) =>
        window.__idb.put("reports", {
          id, schemaVersion: 1, agentId, agentName, deviceId, createdAt: now,
          category: "bac_plein", volumeEstimate: "faible", note: "Background Sync e2e",
          lat: 12.36, lon: -1.53, accuracyM: 12, positionTimestamp: now, positionSource: "gps", positionStatus: "ok",
          photoId: null, photoSha256: null, syncState: "pending", reportSent: false, photoSent: false, attempts: 0,
        }),
      [id, now, session.agentId, session.displayName, deviceId],
    );
    await page.goto("about:blank"); // plus aucune page de l'app : seul le service worker peut envoyer
    const cdp = await ctx.newCDPSession(page);
    const regs = new Promise((res) => cdp.on("ServiceWorker.workerRegistrationUpdated", (e) => res(e.registrations)));
    await cdp.send("ServiceWorker.enable");
    const reg = (await regs).find((r) => r.scopeURL.startsWith(BASE) && !r.isDeleted);
    assert(reg, "enregistrement du service worker trouvé");
    await cdp.send("ServiceWorker.dispatchSyncEvent", { origin: new URL(BASE).origin, registrationId: reg.registrationId, tag: "laabal-sync", lastChance: false });
    const t0 = Date.now();
    let got = inspect(id);
    while (got.found === false && Date.now() - t0 < 20_000) {
      await new Promise((r) => setTimeout(r, 500));
      got = inspect(id);
    }
    assert(got.found !== false && got.rows_with_this_id === 1, "rapport reçu via Background Sync");
    await cdp.detach();
    ok("Background Sync : rapport envoyé par le service worker, app fermée");
    await page.goto(`${BASE}/`);
    await unlock(page);
    await waitState(page, id, "synced");
  }

  // 8. Cinq mauvais mots de passe verrouillent l'écran
  await page.getByRole("button", { name: "Verrouiller" }).click();
  await page.getByRole("heading", { name: "Application verrouillée" }).waitFor();
  for (let i = 0; i < 5; i++) {
    await page.getByLabel("Mot de passe").fill(`faux-${i}`);
    await page.getByRole("button", { name: "Déverrouiller" }).click();
    await page.waitForFunction(
      (n) => {
        const t = document.body.innerText;
        return n < 4 ? t.includes("Mot de passe incorrect") : t.includes("Trop d'essais incorrects");
      },
      i,
    );
  }
  assert(await page.getByLabel("Mot de passe").isDisabled(), "champ mot de passe désactivé après 5 échecs");
  await shot(page, "verrouillage-5-echecs");
  ok("5 mauvais mots de passe : écran de déverrouillage verrouillé");
} catch (e) {
  console.error(e);
  process.exitCode = 1;
} finally {
  await browser.close();
}
console.log(process.exitCode ? "\nScénario en ÉCHEC." : `\nScénario complet : ${step} étapes validées.`);

// Vérifie que Chrome juge la PWA installable (manifeste, icônes, service worker).
// Usage : node e2e/installable.mjs [url]   (défaut http://127.0.0.1:4173)
import { chromium } from "playwright-core";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const BASE = process.argv[2] || process.env.E2E_BASE || "http://127.0.0.1:4173";
// Profil persistant (temporaire) : un profil « incognito » n'est jamais installable.
const profile = mkdtempSync(join(tmpdir(), "laabal-install-"));
const browser = await chromium.launchPersistentContext(profile, {
  channel: process.env.E2E_CHROME ? undefined : "chrome",
  executablePath: process.env.E2E_CHROME,
  headless: !process.env.E2E_HEADED,
});
try {
  const page = await browser.newPage();
  await page.goto(BASE);
  await page.waitForFunction(async () => !!(await navigator.serviceWorker.getRegistration())?.active, null, { timeout: 60_000 });
  const cdp = await page.context().newCDPSession(page);
  const manifest = await cdp.send("Page.getAppManifest");
  const { installabilityErrors } = await cdp.send("Page.getInstallabilityErrors");
  const link = await page.evaluate(() => document.querySelector('link[rel="manifest"]')?.getAttribute("href") ?? null);
  console.log("Lien manifeste dans la page :", link);
  console.log("URL du manifeste :", manifest.url);
  console.log("Erreurs de lecture du manifeste :", manifest.errors.length ? manifest.errors : "aucune");
  console.log("Erreurs d'installabilité :", installabilityErrors.length ? JSON.stringify(installabilityErrors) : "aucune");
  if (manifest.errors.length || installabilityErrors.length || !link) process.exitCode = 1;
  else console.log("=> Chrome considère l'application comme installable.");
} catch (e) {
  console.error(e);
  process.exitCode = 1;
} finally {
  await browser.close();
  rmSync(profile, { recursive: true, force: true });
}

import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

// Hôtes de tunnels HTTPS autorisés pour les tests sur téléphone (Cloudflare Tunnel, ngrok).
const tunnelHosts = [".trycloudflare.com", ".ngrok-free.app", ".ngrok-free.dev", ".ngrok.app", ".ngrok.io"];

/**
 * Fichiers lourds du floutage (~20 Mo). Ils ne sont PAS dans le précache du service worker :
 * la page les télécharge fichier par fichier, avec barre de progression et reprise
 * (src/offline/assets.ts). Taille et empreinte sont figées au build.
 */
const OFFLINE_FILES = [
  "wasm/vision_wasm_internal.js",
  "wasm/vision_wasm_internal.wasm",
  "models/blaze_face_full_range.tflite",
  "models/efficientdet_lite2.tflite",
];
function offlineAssets() {
  return OFFLINE_FILES.map((path) => {
    const file = fileURLToPath(new URL(`./public/${path}`, import.meta.url));
    if (!existsSync(file)) throw new Error(`${path} manquant : lancez node scripts/copy-wasm.mjs (ou pnpm dev / pnpm build)`);
    const data = readFileSync(file);
    return { path, bytes: data.length, rev: createHash("sha256").update(data).digest("hex").slice(0, 12) };
  });
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiTarget = env.API_PROXY_TARGET || "http://127.0.0.1:8001";
  // Le frontend appelle /api en relatif : même origine, pas de CORS nécessaire.
  const proxy: Record<string, ProxyOptions> = {
    "/api": { target: apiTarget, changeOrigin: false, xfwd: true },
  };
  const extraHosts = (env.ALLOWED_HOSTS || "").split(",").map((h) => h.trim()).filter(Boolean);

  return {
    // Version affichée (support terrain) ; chaque build produit un nouveau service worker.
    define: {
      __APP_BUILD__: JSON.stringify(new Date().toISOString().slice(0, 16).replace("T", " ")),
      __OFFLINE_ASSETS__: JSON.stringify(offlineAssets()),
    },
    plugins: [
      react(),
      VitePWA({
        strategies: "injectManifest",
        srcDir: "src",
        filename: "sw.ts",
        registerType: "prompt",
        injectRegister: false,
        manifest: {
          id: "/",
          name: "Laabal – Signaler",
          short_name: "Signaler",
          description: "Signalement terrain des dépôts d'ordures – assainissement de Ouagadougou",
          lang: "fr",
          dir: "ltr",
          start_url: "/",
          scope: "/",
          display: "standalone",
          orientation: "portrait",
          background_color: "#0b6e4f",
          theme_color: "#0b6e4f",
          categories: ["utilities", "productivity"],
          icons: [
            { src: "icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
            { src: "icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
            { src: "icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
          ],
        },
        injectManifest: {
          // Précache = app shell seulement (< 1 Mo) : installation rapide, même sur réseau lent.
          // WASM et modèles (/wasm, /models) : cache dédié rempli par la page (src/offline/assets.ts).
          globPatterns: ["**/*.{js,css,html,png,svg,ico,webmanifest,woff2}"],
          globIgnores: ["**/wasm/**", "**/models/**", "bench.html"],
          maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
        },
        devOptions: { enabled: false, type: "module" },
      }),
    ],
    // 127.0.0.1 explicite : sous Windows, « localhost » ne lie que ::1 (IPv6) et les tunnels
    // (cloudflared, ngrok) qui visent 127.0.0.1 renvoient alors une erreur 502.
    server: { host: "127.0.0.1", port: 5173, proxy, allowedHosts: [...tunnelHosts, ...extraHosts] },
    preview: { host: "127.0.0.1", port: 4173, proxy, allowedHosts: [...tunnelHosts, ...extraHosts] },
    build: { target: "es2022", sourcemap: false },
    // Évite un rechargement de page en dev au premier import (dynamique) de MediaPipe.
    optimizeDeps: { include: ["@mediapipe/tasks-vision"] },
  };
});

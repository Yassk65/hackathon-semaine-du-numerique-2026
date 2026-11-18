import { defineConfig, loadEnv, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

// Hôtes de tunnels HTTPS autorisés pour les tests sur téléphone (Cloudflare Tunnel, ngrok).
const tunnelHosts = [
  ".trycloudflare.com",
  ".ngrok-free.app",
  ".ngrok-free.dev",
  ".ngrok.app",
  ".ngrok.io",
];

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiTarget = env.API_PROXY_TARGET || "http://127.0.0.1:8000";
  // Le frontend appelle /api en relatif : même origine, pas de CORS nécessaire.
  const proxy: Record<string, ProxyOptions> = {
    "/api": { target: apiTarget, changeOrigin: false, xfwd: true },
  };
  const extraHosts = (env.ALLOWED_HOSTS || "").split(",").map((h) => h.trim()).filter(Boolean);

  return {
    // Version affichée (support terrain) ; chaque build produit un nouveau service worker.
    define: { __APP_BUILD__: JSON.stringify(new Date().toISOString().slice(0, 16).replace("T", " ")) },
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
          // App shell + modèles MediaPipe + WASM + polices : tout est précaché.
          globPatterns: ["**/*.{js,css,html,png,svg,ico,webmanifest,wasm,tflite,woff2}"],
          maximumFileSizeToCacheInBytes: 16 * 1024 * 1024,
        },
        devOptions: { enabled: false, type: "module" },
      }),
    ],
    server: { port: 5173, proxy, allowedHosts: [...tunnelHosts, ...extraHosts] },
    preview: { port: 4173, proxy, allowedHosts: [...tunnelHosts, ...extraHosts] },
    build: { target: "es2022", sourcemap: false },
  };
});

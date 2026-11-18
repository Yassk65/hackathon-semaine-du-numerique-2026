// Copie le WASM MediaPipe (variante SIMD uniquement) dans public/wasm/ pour qu'il soit
// servi localement et précaché par le service worker. Aucun CDN au runtime.
import { copyFileSync, mkdirSync, existsSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "node_modules", "@mediapipe", "tasks-vision", "wasm");
const dst = join(root, "public", "wasm");
const files = ["vision_wasm_internal.js", "vision_wasm_internal.wasm"];

mkdirSync(dst, { recursive: true });
for (const f of files) {
  const from = join(src, f);
  const to = join(dst, f);
  if (!existsSync(from)) {
    console.error(`[copy-wasm] introuvable : ${from} (pnpm install ?)`);
    process.exit(1);
  }
  if (existsSync(to) && statSync(to).size === statSync(from).size) continue;
  copyFileSync(from, to);
  console.log(`[copy-wasm] ${f} -> public/wasm/`);
}

for (const m of ["blaze_face_short_range.tflite", "efficientdet_lite0.tflite"]) {
  if (!existsSync(join(root, "public", "models", m))) {
    console.warn(`[copy-wasm] modèle manquant : public/models/${m} (lancez node scripts/fetch-models.mjs)`);
  }
}

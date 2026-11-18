// Télécharge UNE FOIS (à l'installation, pas au runtime) les modèles MediaPipe dans public/models/.
// Les fichiers sont ensuite commités et servis localement par l'application.
import { mkdirSync, existsSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const dst = join(root, "public", "models");
const models = {
  "blaze_face_short_range.tflite":
    "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
  "efficientdet_lite0.tflite":
    "https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite",
};

mkdirSync(dst, { recursive: true });
for (const [name, url] of Object.entries(models)) {
  const to = join(dst, name);
  if (existsSync(to)) {
    console.log(`[fetch-models] déjà présent : ${name}`);
    continue;
  }
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${name}: HTTP ${res.status}`);
  writeFileSync(to, Buffer.from(await res.arrayBuffer()));
  console.log(`[fetch-models] ${name} téléchargé`);
}

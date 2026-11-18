/**
 * Détecteurs MediaPipe chargés à la demande (premier accès à l'écran photo), depuis des fichiers
 * servis localement (cache hors ligne, voir src/offline/assets.ts) : aucun CDN, fonctionne en mode avion.
 *
 * Modèles retenus après banc d'essai (frontend/bench/) sur des photos de rue de Ouagadougou :
 *  - BlazeFace « full range » : visages jusqu'à ~5 m (le « short range » est fait pour les selfies) ;
 *  - EfficientDet-Lite2 int8 (COCO) : nettement plus de personnes et véhicules que Lite0.
 */
import type { FaceDetector, ObjectDetector } from "@mediapipe/tasks-vision";
import { assetUrl } from "../offline/assets";
export const VEHICLE_CLASSES = ["car", "motorcycle", "truck", "bus"] as const;
export const OBJECT_CLASSES = ["person", ...VEHICLE_CLASSES];

export const FACE_MODEL_FILE = "blaze_face_full_range.tflite";
export const OBJECT_MODEL_FILE = "efficientdet_lite2.tflite";

export interface DetectorConfig {
  /** Grilles de tuiles (n×n) en plus de l'image entière, par détecteur. */
  faceTiles: number[];
  objectTiles: number[];
  faceThreshold: number;
  objectThreshold: number;
  /** Plus grand côté des copies envoyées aux détecteurs. */
  detectPx: number;
  /** Détecteur de plaques par analyse d'image (sans modèle). */
  plates: boolean;
}

// URL versionnées (?rev=) : servies par le service worker depuis le cache des fichiers hors ligne.
const fileset = () => ({
  wasmLoaderPath: assetUrl("wasm/vision_wasm_internal.js"),
  wasmBinaryPath: assetUrl("wasm/vision_wasm_internal.wasm"),
});

const faceCache = new Map<number, Promise<FaceDetector>>();
const objectCache = new Map<number, Promise<ObjectDetector>>();

function memo<T>(cache: Map<number, Promise<T>>, key: number, make: () => Promise<T>): Promise<T> {
  let p = cache.get(key);
  if (!p) {
    p = make();
    cache.set(key, p);
    p.catch(() => cache.delete(key)); // nouvel essai possible à la prochaine photo
  }
  return p;
}

function loadFaceDetector(threshold: number): Promise<FaceDetector> {
  return memo(faceCache, threshold, async () => {
    const vision = await import("@mediapipe/tasks-vision");
    return vision.FaceDetector.createFromOptions(fileset(), {
      baseOptions: { modelAssetPath: assetUrl(`models/${FACE_MODEL_FILE}`), delegate: "CPU" },
      runningMode: "IMAGE",
      minDetectionConfidence: threshold,
      minSuppressionThreshold: 0.3,
    });
  });
}

function loadObjectDetector(threshold: number): Promise<ObjectDetector> {
  return memo(objectCache, threshold, async () => {
    const vision = await import("@mediapipe/tasks-vision");
    return vision.ObjectDetector.createFromOptions(fileset(), {
      baseOptions: { modelAssetPath: assetUrl(`models/${OBJECT_MODEL_FILE}`), delegate: "CPU" },
      runningMode: "IMAGE",
      scoreThreshold: threshold,
      maxResults: 100,
      categoryAllowlist: OBJECT_CLASSES,
    });
  });
}

export interface Detectors {
  face: FaceDetector;
  object: ObjectDetector;
}

export async function loadDetectors(cfg: DetectorConfig): Promise<Detectors> {
  const [face, object] = await Promise.all([loadFaceDetector(cfg.faceThreshold), loadObjectDetector(cfg.objectThreshold)]);
  return { face, object };
}

let busy = 0;
/** Signale une détection en cours (on ne libère pas les modèles pendant un calcul). */
export async function withDetectorsInUse<T>(fn: () => Promise<T>): Promise<T> {
  busy += 1;
  try {
    return await fn();
  } finally {
    busy -= 1;
  }
}

/**
 * Libère la mémoire des modèles (plusieurs dizaines de Mo de WASM). Appelé quand l'app passe en
 * arrière-plan (appareil photo du téléphone, galerie, autre app) : une page légère a beaucoup moins
 * de risques d'être fermée par Android. Rechargés à la photo suivante (~1 s, depuis le cache local).
 */
export async function releaseDetectors(): Promise<void> {
  if (busy > 0) return;
  const all = [...faceCache.values(), ...objectCache.values()];
  faceCache.clear();
  objectCache.clear();
  for (const p of all) {
    try {
      (await p).close();
    } catch {
      /* déjà libéré ou jamais chargé */
    }
  }
}

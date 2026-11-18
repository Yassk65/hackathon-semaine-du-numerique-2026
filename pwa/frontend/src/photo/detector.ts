/**
 * Détecteurs MediaPipe chargés à la demande (premier accès à l'écran photo), depuis des fichiers
 * servis localement et précachés par le service worker : aucun CDN, fonctionne en mode avion.
 */
import type { FaceDetector, ObjectDetector } from "@mediapipe/tasks-vision";

const BASE = import.meta.env.BASE_URL;
export const VEHICLE_CLASSES = ["car", "motorcycle", "truck", "bus"] as const;
export const OBJECT_CLASSES = ["person", ...VEHICLE_CLASSES];
export const SCORE_THRESHOLD = 0.3; // bas exprès : mieux vaut sur-flouter

export interface Detectors {
  face: FaceDetector;
  object: ObjectDetector;
}

let loading: Promise<Detectors> | null = null;

export function loadDetectors(): Promise<Detectors> {
  if (!loading) {
    loading = (async () => {
      const vision = await import("@mediapipe/tasks-vision");
      const fileset = {
        wasmLoaderPath: `${BASE}wasm/vision_wasm_internal.js`,
        wasmBinaryPath: `${BASE}wasm/vision_wasm_internal.wasm`,
      };
      const face = await vision.FaceDetector.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: `${BASE}models/blaze_face_short_range.tflite`, delegate: "CPU" },
        runningMode: "IMAGE",
        minDetectionConfidence: SCORE_THRESHOLD,
        minSuppressionThreshold: 0.3,
      });
      const object = await vision.ObjectDetector.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: `${BASE}models/efficientdet_lite0.tflite`, delegate: "CPU" },
        runningMode: "IMAGE",
        scoreThreshold: SCORE_THRESHOLD,
        maxResults: 50,
        categoryAllowlist: OBJECT_CLASSES,
      });
      return { face, object };
    })();
    loading.catch(() => {
      loading = null; // nouvel essai possible à la prochaine photo
    });
  }
  return loading;
}

/** Démarre le chargement en arrière-plan (écran photo ouvert), sans bloquer. */
export function preloadDetectors(): void {
  void loadDetectors().catch(() => undefined);
}

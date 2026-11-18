/**
 * Pipeline photo, entièrement sur l'appareil :
 *  fichier -> image de travail 1280 px max (orientation corrigée) -> détection (copie ~640 px + tuiles)
 *  -> masques (pixellisation forte / rectangle opaque) -> JPEG 0,8 réencodé (sans EXIF) -> SHA-256.
 * L'original n'est jamais stocké ni envoyé ; les objets intermédiaires sont libérés.
 */
import { loadDetectors, VEHICLE_CLASSES, withDetectorsInUse, type DetectorConfig, type Detectors } from "./detector";
import { detectPlates } from "./plates";
import { blockSize, dedupe, PADDING, padAndClamp, tiles, type Rect, type Zone } from "./zones";
import { uuidv4 } from "../lib/uuid";

export const WORK_MAX_PX = 1280;
export const DETECT_PX = 640;
export const JPEG_QUALITY = 0.8;

function canvas(w: number, h: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

function ctx2d(c: HTMLCanvasElement): CanvasRenderingContext2D {
  const g = c.getContext("2d", { willReadFrequently: false });
  if (!g) throw new Error("Canvas 2D indisponible");
  return g;
}

/** Libère la mémoire d'un canvas (pixels de l'image non floutée compris). */
export function releaseCanvas(c: HTMLCanvasElement | null | undefined): void {
  if (!c) return;
  c.width = 0;
  c.height = 0;
}

async function decode(file: Blob): Promise<ImageBitmap | HTMLImageElement> {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    // Repli : décodage par <img> (orientation EXIF appliquée par défaut dans Chrome).
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.decoding = "async";
      img.src = url;
      await img.decode();
      return img;
    } finally {
      URL.revokeObjectURL(url);
    }
  }
}

/** Charge le fichier capturé en image de travail (1280 px max). L'original décodé est libéré aussitôt. */
export async function loadWorkingImage(file: Blob): Promise<HTMLCanvasElement> {
  const src = await decode(file);
  try {
    const sw = "naturalWidth" in src ? src.naturalWidth : src.width;
    const sh = "naturalHeight" in src ? src.naturalHeight : src.height;
    if (!sw || !sh) throw new Error("image vide");
    const scale = Math.min(1, WORK_MAX_PX / Math.max(sw, sh));
    const c = canvas(Math.round(sw * scale), Math.round(sh * scale));
    const g = ctx2d(c);
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = "high";
    g.drawImage(src, 0, 0, c.width, c.height);
    return c;
  } finally {
    if ("close" in src) src.close();
    else src.src = "";
  }
}

/**
 * Image de travail directement depuis une image vidéo (caméra intégrée) : aucune copie pleine
 * résolution, aucun fichier intermédiaire.
 */
export function workingImageFromVideo(video: HTMLVideoElement): HTMLCanvasElement {
  const sw = video.videoWidth;
  const sh = video.videoHeight;
  if (!sw || !sh) throw new Error("caméra pas encore prête");
  const scale = Math.min(1, WORK_MAX_PX / Math.max(sw, sh));
  const c = canvas(Math.round(sw * scale), Math.round(sh * scale));
  const g = ctx2d(c);
  g.imageSmoothingEnabled = true;
  g.imageSmoothingQuality = "high";
  g.drawImage(video, 0, 0, c.width, c.height);
  return c;
}

/** Copie réduite d'une région de l'image de travail, pour la détection. */
function regionCopy(work: HTMLCanvasElement, r: Rect, maxPx: number): { c: HTMLCanvasElement; scale: number } {
  const scale = Math.min(1, maxPx / Math.max(r.w, r.h));
  const c = canvas(Math.max(1, Math.round(r.w * scale)), Math.max(1, Math.round(r.h * scale)));
  ctx2d(c).drawImage(work, r.x, r.y, r.w, r.h, 0, 0, c.width, c.height);
  return { c, scale };
}

export interface DetectionResult {
  zones: Zone[];
  detector: "mediapipe" | "none";
  autoFailed: boolean;
  error?: string;
  timings?: { loadMs: number; faceMs: number; objectMs: number; inferences: number };
}

/**
 * Réglage retenu après banc d'essai sur des photos de rue de Ouagadougou (frontend/bench/) :
 * BlazeFace full range (visages jusqu'à ~5 m) sur image entière + tuiles 2×2 et 3×3,
 * EfficientDet-Lite2 (personnes, véhicules) sur image entière + tuiles 2×2, plaques par analyse d'image.
 */
export const DEFAULT_CONFIG: DetectorConfig = {
  faceTiles: [2, 3],
  objectTiles: [2],
  faceThreshold: 0.35,
  objectThreshold: 0.25,
  detectPx: DETECT_PX,
  plates: true,
};

export type DetectionStep = "models" | "faces" | "objects" | "plates";

/**
 * Visages, personnes et véhicules sur l'image entière puis sur des tuiles qui se chevauchent,
 * puis plaques. Si MediaPipe échoue (modèles absents, WASM non supporté...) : plaques + masque manuel.
 */
export function detectZones(
  work: HTMLCanvasElement,
  cfg: DetectorConfig = DEFAULT_CONFIG,
  onStep?: (s: DetectionStep) => void,
): Promise<DetectionResult> {
  return withDetectorsInUse(() => detectZonesImpl(work, cfg, onStep));
}

async function detectZonesImpl(
  work: HTMLCanvasElement,
  cfg: DetectorConfig,
  onStep?: (s: DetectionStep) => void,
): Promise<DetectionResult> {
  const t0 = performance.now();
  // Laisse l'interface afficher l'étape avant un calcul bloquant.
  const step = async (s: DetectionStep) => {
    onStep?.(s);
    await new Promise((r) => setTimeout(r, 0));
  };
  await step("models");
  let d: Detectors | null = null;
  let error: string | undefined;
  try {
    d = await loadDetectors(cfg);
  } catch (e) {
    error = (e as Error).message;
  }
  const t1 = performance.now();
  const W = work.width;
  const H = work.height;
  const found: Zone[] = [];
  let inferences = 0;
  const push = (kind: Zone["kind"], r: Rect, score?: number) => {
    const p = padAndClamp(r, PADDING[kind], W, H);
    if (p.w >= 4 && p.h >= 4) found.push({ id: uuidv4(), kind, ...p, score, enabled: true });
  };
  const regions = (grids: number[]) => [{ x: 0, y: 0, w: W, h: H }, ...grids.flatMap((n) => tiles(W, H, n))];
  let t2 = t1;
  if (d) try {
    await step("faces");
    for (const region of regions(cfg.faceTiles)) {
      const { c, scale } = regionCopy(work, region, cfg.detectPx);
      try {
        inferences += 1;
        for (const det of d.face.detect(c).detections) {
          const b = det.boundingBox;
          if (!b) continue;
          push("face", { x: region.x + b.originX / scale, y: region.y + b.originY / scale, w: b.width / scale, h: b.height / scale }, det.categories[0]?.score);
        }
      } finally {
        releaseCanvas(c);
      }
    }
    t2 = performance.now();
    await step("objects");
    for (const region of regions(cfg.objectTiles)) {
      const { c, scale } = regionCopy(work, region, cfg.detectPx);
      try {
        inferences += 1;
        for (const det of d.object.detect(c).detections) {
          const b = det.boundingBox;
          const label = det.categories[0]?.categoryName ?? "";
          if (!b) continue;
          const kind = label === "person" ? "person" : (VEHICLE_CLASSES as readonly string[]).includes(label) ? "vehicle" : null;
          if (!kind) continue;
          push(kind, { x: region.x + b.originX / scale, y: region.y + b.originY / scale, w: b.width / scale, h: b.height / scale }, det.categories[0]?.score);
        }
      } finally {
        releaseCanvas(c);
      }
    }
  } catch (e) {
    error = (e as Error).message;
  }
  if (cfg.plates) {
    // Plaques : analyse de l'image de travail en pleine résolution (caractères trop fins à 640 px).
    // Indépendant de MediaPipe : fonctionne même si un véhicule n'a pas été reconnu.
    await step("plates");
    try {
      const px = ctx2d(work).getImageData(0, 0, W, H);
      for (const r of detectPlates({ data: px.data, width: W, height: H })) push("plate", r);
    } catch {
      /* analyse impossible : les autres masques restent valables */
    }
  }
  const t3 = performance.now();
  const failed = !d || !!error;
  return {
    zones: dedupe(found),
    detector: failed ? "none" : "mediapipe",
    autoFailed: failed,
    error,
    timings: { loadMs: Math.round(t1 - t0), faceMs: Math.round(t2 - t1), objectMs: Math.round(t3 - t2), inferences },
  };
}

/** Pixellisation forte d'une zone : ~6 blocs sur le petit côté (jamais un léger flou). */
function pixelate(g: CanvasRenderingContext2D, src: HTMLCanvasElement, r: Rect): void {
  const b = blockSize(r);
  const sw = Math.max(1, Math.ceil(r.w / b));
  const sh = Math.max(1, Math.ceil(r.h / b));
  const small = canvas(sw, sh);
  const sg = ctx2d(small);
  sg.imageSmoothingEnabled = true;
  sg.imageSmoothingQuality = "medium";
  sg.drawImage(src, r.x, r.y, r.w, r.h, 0, 0, sw, sh);
  g.imageSmoothingEnabled = false;
  g.drawImage(small, 0, 0, sw, sh, r.x, r.y, r.w, r.h);
  g.imageSmoothingEnabled = true;
  releaseCanvas(small);
}

/** Image masquée (nouveau canvas). Visages, plaques et zones manuelles : rectangle opaque ; le reste : pixellisé. */
export function composeMasked(work: HTMLCanvasElement, zones: Zone[]): HTMLCanvasElement {
  const out = canvas(work.width, work.height);
  const g = ctx2d(out);
  g.drawImage(work, 0, 0);
  const on = zones.filter((z) => z.enabled);
  for (const z of on) if (z.kind === "person" || z.kind === "vehicle") pixelate(g, work, z);
  g.fillStyle = "#3a3a3a";
  for (const z of on) if (z.kind === "face" || z.kind === "plate" || z.kind === "manual") g.fillRect(z.x, z.y, z.w, z.h);
  return out;
}

export async function exportJpeg(c: HTMLCanvasElement): Promise<Blob> {
  const blob = await new Promise<Blob | null>((res) => c.toBlob(res, "image/jpeg", JPEG_QUALITY));
  if (!blob || blob.type !== "image/jpeg") throw new Error("Encodage JPEG impossible");
  return blob;
}

export async function sha256Hex(blob: Blob): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

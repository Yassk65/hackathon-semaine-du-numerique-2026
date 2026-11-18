/**
 * Pipeline photo, entièrement sur l'appareil :
 *  fichier -> image de travail 1280 px max (orientation corrigée) -> détection (copie ~640 px + tuiles)
 *  -> masques (pixellisation forte / rectangle opaque) -> JPEG 0,8 réencodé (sans EXIF) -> SHA-256.
 * L'original n'est jamais stocké ni envoyé ; les objets intermédiaires sont libérés.
 */
import { loadDetectors, VEHICLE_CLASSES } from "./detector";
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
}

/**
 * Visages (image entière + tuiles 3×3), personnes et véhicules (image entière + tuiles 2×2).
 * En cas d'échec (modèles absents, WASM non supporté...) : masque manuel seul.
 */
export async function detectZones(work: HTMLCanvasElement): Promise<DetectionResult> {
  let d;
  try {
    d = await loadDetectors();
  } catch (e) {
    return { zones: [], detector: "none", autoFailed: true, error: (e as Error).message };
  }
  const W = work.width;
  const H = work.height;
  const found: Zone[] = [];
  const push = (kind: Zone["kind"], r: Rect, score?: number) => {
    const p = padAndClamp(r, PADDING[kind], W, H);
    if (p.w >= 4 && p.h >= 4) found.push({ id: uuidv4(), kind, ...p, score, enabled: true });
  };
  try {
    const full = { x: 0, y: 0, w: W, h: H };
    for (const region of [full, ...tiles(W, H, 3)]) {
      const { c, scale } = regionCopy(work, region, DETECT_PX);
      try {
        for (const det of d.face.detect(c).detections) {
          const b = det.boundingBox;
          if (!b) continue;
          push("face", { x: region.x + b.originX / scale, y: region.y + b.originY / scale, w: b.width / scale, h: b.height / scale }, det.categories[0]?.score);
        }
      } finally {
        releaseCanvas(c);
      }
    }
    for (const region of [full, ...tiles(W, H, 2)]) {
      const { c, scale } = regionCopy(work, region, DETECT_PX);
      try {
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
    return { zones: dedupe(found), detector: "none", autoFailed: true, error: (e as Error).message };
  }
  return { zones: dedupe(found), detector: "mediapipe", autoFailed: false };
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

/** Image masquée (nouveau canvas). Visages et zones manuelles : rectangle opaque ; le reste : pixellisé. */
export function composeMasked(work: HTMLCanvasElement, zones: Zone[]): HTMLCanvasElement {
  const out = canvas(work.width, work.height);
  const g = ctx2d(out);
  g.drawImage(work, 0, 0);
  const on = zones.filter((z) => z.enabled);
  for (const z of on) if (z.kind === "person" || z.kind === "vehicle") pixelate(g, work, z);
  g.fillStyle = "#3a3a3a";
  for (const z of on) if (z.kind === "face" || z.kind === "manual") g.fillRect(z.x, z.y, z.w, z.h);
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

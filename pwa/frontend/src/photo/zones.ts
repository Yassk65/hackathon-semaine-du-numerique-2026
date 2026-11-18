/** Zones à masquer et opérations géométriques pures (testables sans navigateur). */

export type ZoneKind = "face" | "person" | "vehicle" | "plate" | "manual";

export interface Zone {
  id: string;
  kind: ZoneKind;
  x: number;
  y: number;
  w: number;
  h: number;
  score?: number;
  enabled: boolean;
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Marge ajoutée autour des boîtes détectées (sur-floutage volontaire). */
export const PADDING: Record<ZoneKind, number> = { face: 0.3, person: 0.1, vehicle: 0.06, plate: 0.5, manual: 0 };

export function padAndClamp(r: Rect, pad: number, width: number, height: number): Rect {
  const px = r.w * pad;
  const py = r.h * pad;
  const x0 = Math.max(0, Math.floor(r.x - px));
  const y0 = Math.max(0, Math.floor(r.y - py));
  const x1 = Math.min(width, Math.ceil(r.x + r.w + px));
  const y1 = Math.min(height, Math.ceil(r.y + r.h + py));
  return { x: x0, y: y0, w: Math.max(0, x1 - x0), h: Math.max(0, y1 - y0) };
}

export function iou(a: Rect, b: Rect): number {
  const x0 = Math.max(a.x, b.x);
  const y0 = Math.max(a.y, b.y);
  const x1 = Math.min(a.x + a.w, b.x + b.w);
  const y1 = Math.min(a.y + a.h, b.y + b.h);
  const inter = Math.max(0, x1 - x0) * Math.max(0, y1 - y0);
  const union = a.w * a.h + b.w * b.h - inter;
  return union > 0 ? inter / union : 0;
}

/** Fusionne les doublons (même type, forte superposition) issus des passes sur tuiles. */
export function dedupe(zones: Zone[], threshold = 0.5): Zone[] {
  const sorted = [...zones].sort((a, b) => b.w * b.h - a.w * a.h);
  const kept: Zone[] = [];
  for (const z of sorted) {
    const dup = kept.find((k) => k.kind === z.kind && (iou(k, z) > threshold || contains(k, z)));
    if (!dup) kept.push(z);
  }
  return kept;
}

function contains(outer: Rect, inner: Rect): boolean {
  return inner.x >= outer.x && inner.y >= outer.y && inner.x + inner.w <= outer.x + outer.w && inner.y + inner.h <= outer.y + outer.h;
}

/** Tuiles qui se chevauchent (grille n×n) pour détecter les petits visages et personnes. */
export function tiles(width: number, height: number, n: number, overlap = 0.25): Rect[] {
  if (n <= 1) return [{ x: 0, y: 0, w: width, h: height }];
  const tw = Math.ceil(width / (n - (n - 1) * overlap));
  const th = Math.ceil(height / (n - (n - 1) * overlap));
  const out: Rect[] = [];
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < n; j++) {
      const x = Math.min(width - tw, Math.round(i * tw * (1 - overlap)));
      const y = Math.min(height - th, Math.round(j * th * (1 - overlap)));
      out.push({ x: Math.max(0, x), y: Math.max(0, y), w: Math.min(tw, width), h: Math.min(th, height) });
    }
  }
  return out;
}

/** Zone sous un point (la plus petite d'abord, pour pouvoir viser une zone incluse dans une autre). */
export function zoneAt(zones: Zone[], px: number, py: number): Zone | undefined {
  return zones
    .filter((z) => px >= z.x && px <= z.x + z.w && py >= z.y && py <= z.y + z.h)
    .sort((a, b) => a.w * a.h - b.w * b.h)[0];
}

export function normalizeRect(x0: number, y0: number, x1: number, y1: number): Rect {
  return { x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.abs(x1 - x0), h: Math.abs(y1 - y0) };
}

/** Taille de bloc de pixellisation : au plus ~6 blocs sur le petit côté (illisible), 8 px minimum. */
export function blockSize(r: Rect): number {
  return Math.max(8, Math.round(Math.min(r.w, r.h) / 6));
}

export function countByKind(zones: Zone[]) {
  const on = zones.filter((z) => z.enabled);
  return {
    faces: on.filter((z) => z.kind === "face").length,
    persons: on.filter((z) => z.kind === "person").length,
    vehicles: on.filter((z) => z.kind === "vehicle").length,
    plates: on.filter((z) => z.kind === "plate").length,
    manualMasks: on.filter((z) => z.kind === "manual").length,
  };
}

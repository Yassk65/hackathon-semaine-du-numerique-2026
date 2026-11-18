/**
 * Détecteur de plaques d'immatriculation par analyse d'image classique (aucun modèle, aucun réseau).
 * Principe : une plaque est une zone compacte de caractères contrastés alignés horizontalement.
 *  1. niveaux de gris, gradients horizontaux (traits verticaux des caractères) ;
 *  2. seuillage adaptatif, fermeture horizontale (fusion des caractères en un bloc) ;
 *  3. composantes connexes, filtrées par taille, proportions, densité, contraste et nombre de
 *     transitions clair/sombre (≥ 6 ≈ plusieurs caractères).
 * Volontairement permissif (mieux vaut masquer une enseigne qu'oublier une plaque).
 */
import type { Rect } from "./zones";

export interface GrayImage {
  data: Uint8ClampedArray | Uint8Array; // RGBA
  width: number;
  height: number;
}

export interface PlateOptions {
  minWidthFrac: number;
  maxWidthFrac: number;
  minAspect: number;
  maxAspect: number;
  minTransitions: number;
  minContrast: number;
}

export const PLATE_DEFAULTS: PlateOptions = {
  minWidthFrac: 0.025,
  maxWidthFrac: 0.45,
  minAspect: 0.9,
  maxAspect: 6.5,
  minTransitions: 6,
  minContrast: 38,
};

function toGray(img: GrayImage): Uint8Array {
  const { data, width, height } = img;
  const g = new Uint8Array(width * height);
  for (let i = 0, j = 0; i < g.length; i++, j += 4) g[i] = (data[j] * 77 + data[j + 1] * 150 + data[j + 2] * 29) >> 8;
  return g;
}

/** Fermeture morphologique 1D (dilatation puis érosion) le long des lignes ou des colonnes. */
function close1d(src: Uint8Array, w: number, h: number, k: number, horizontal: boolean): Uint8Array {
  const dil = new Uint8Array(src.length);
  const out = new Uint8Array(src.length);
  const [n, m] = horizontal ? [h, w] : [w, h];
  const at = (a: number, b: number) => (horizontal ? a * w + b : b * w + a);
  for (const [from, to, isDil] of [
    [src, dil, true],
    [dil, out, false],
  ] as const) {
    for (let a = 0; a < n; a++) {
      // Somme glissante des pixels actifs sur une fenêtre de 2k+1
      let sum = 0;
      for (let b = 0; b < Math.min(k, m); b++) sum += from[at(a, b)];
      for (let b = 0; b < m; b++) {
        if (b + k < m) sum += from[at(a, b + k)];
        if (b - k - 1 >= 0) sum -= from[at(a, b - k - 1)];
        const win = Math.min(m - 1, b + k) - Math.max(0, b - k) + 1;
        to[at(a, b)] = isDil ? (sum > 0 ? 1 : 0) : sum === win ? 1 : 0;
      }
    }
  }
  return out;
}

interface Box {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  n: number;
}

function components(mask: Uint8Array, w: number, h: number): Box[] {
  const seen = new Uint8Array(mask.length);
  const boxes: Box[] = [];
  const stack = new Int32Array(mask.length);
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i] || seen[i]) continue;
    let sp = 0;
    stack[sp++] = i;
    seen[i] = 1;
    const b: Box = { x0: w, y0: h, x1: 0, y1: 0, n: 0 };
    while (sp) {
      const p = stack[--sp];
      const x = p % w;
      const y = (p / w) | 0;
      b.n++;
      if (x < b.x0) b.x0 = x;
      if (x > b.x1) b.x1 = x;
      if (y < b.y0) b.y0 = y;
      if (y > b.y1) b.y1 = y;
      if (x > 0 && mask[p - 1] && !seen[p - 1]) (seen[p - 1] = 1), (stack[sp++] = p - 1);
      if (x < w - 1 && mask[p + 1] && !seen[p + 1]) (seen[p + 1] = 1), (stack[sp++] = p + 1);
      if (y > 0 && mask[p - w] && !seen[p - w]) (seen[p - w] = 1), (stack[sp++] = p - w);
      if (y < h - 1 && mask[p + w] && !seen[p + w]) (seen[p + w] = 1), (stack[sp++] = p + w);
    }
    boxes.push(b);
  }
  return boxes;
}

/** Nombre max de transitions clair/sombre sur quelques lignes horizontales de la boîte. */
function transitions(g: Uint8Array, w: number, b: Box, mean: number): number {
  let best = 0;
  for (const f of [0.3, 0.45, 0.6, 0.75]) {
    const y = Math.round(b.y0 + f * (b.y1 - b.y0));
    let t = 0;
    let prev = g[y * w + b.x0] > mean;
    for (let x = b.x0 + 1; x <= b.x1; x++) {
      const cur = g[y * w + x] > mean;
      if (cur !== prev) t++;
      prev = cur;
    }
    best = Math.max(best, t);
  }
  return best;
}

export function detectPlates(img: GrayImage, opts: PlateOptions = PLATE_DEFAULTS): Rect[] {
  const { width: w, height: h } = img;
  const g = toGray(img);

  // Gradient horizontal (traits verticaux des caractères)
  const gx = new Uint8Array(w * h);
  let sum = 0;
  let sum2 = 0;
  for (let y = 0; y < h; y++) {
    for (let x = 1; x < w - 1; x++) {
      const v = Math.abs(g[y * w + x + 1] - g[y * w + x - 1]);
      gx[y * w + x] = v;
      sum += v;
      sum2 += v * v;
    }
  }
  const n = w * h;
  const mean = sum / n;
  const std = Math.sqrt(Math.max(0, sum2 / n - mean * mean));
  const thr = Math.max(28, mean + 1.5 * std);
  const edges = new Uint8Array(n);
  for (let i = 0; i < n; i++) edges[i] = gx[i] > thr ? 1 : 0;

  // Fusion des caractères (horizontal) puis des deux lignes d'une plaque de moto (vertical)
  const kx = Math.max(2, Math.round(w / 90));
  const ky = Math.max(1, Math.round(h / 160));
  const blobs = close1d(close1d(edges, w, h, kx, true), w, h, ky, false);

  const out: Rect[] = [];
  for (const b of components(blobs, w, h)) {
    const bw = b.x1 - b.x0 + 1;
    const bh = b.y1 - b.y0 + 1;
    if (bw < w * opts.minWidthFrac || bw > w * opts.maxWidthFrac || bh < 6 || bh > h * 0.4) continue;
    const aspect = bw / bh;
    if (aspect < opts.minAspect || aspect > opts.maxAspect) continue;
    if (b.n / (bw * bh) < 0.45) continue; // bloc compact

    // Statistiques dans la boîte : densité de contours, contraste, transitions
    let e = 0;
    let s = 0;
    let s2 = 0;
    for (let y = b.y0; y <= b.y1; y++) {
      for (let x = b.x0; x <= b.x1; x++) {
        const i = y * w + x;
        e += edges[i];
        s += g[i];
        s2 += g[i] * g[i];
      }
    }
    const area = bw * bh;
    const density = e / area;
    const m = s / area;
    const contrast = Math.sqrt(Math.max(0, s2 / area - m * m));
    if (density < 0.06 || density > 0.55 || contrast < opts.minContrast) continue;
    if (transitions(g, w, b, m) < opts.minTransitions) continue;
    out.push({ x: b.x0, y: b.y0, w: bw, h: bh });
  }
  return out;
}

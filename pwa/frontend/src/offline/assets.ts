/**
 * Téléchargement des fichiers lourds du floutage (WASM MediaPipe + modèles, ~20 Mo) dans un cache
 * dédié, depuis la page : barre de progression, vérification d'intégrité (SHA-256), détection de
 * blocage, reprise fichier par fichier (les fichiers déjà reçus ne sont pas retéléchargés).
 * Le service worker sert ensuite ces fichiers depuis ce cache, y compris en mode avion.
 */

export interface OfflineAsset {
  path: string; // relatif à la base, ex. "models/efficientdet_lite2.tflite"
  bytes: number;
  rev: string; // 12 premiers caractères hexadécimaux du SHA-256
}

import { ASSET_CACHE } from "./constants";

export { ASSET_CACHE };
export const OFFLINE_ASSETS: OfflineAsset[] = typeof __OFFLINE_ASSETS__ !== "undefined" ? __OFFLINE_ASSETS__ : [];
const BASE: string = import.meta.env?.BASE_URL ?? "/";
const STALL_MS = 30_000; // aucun octet reçu pendant 30 s : on abandonne (reprise possible)

/** URL versionnée d'un fichier lourd : c'est aussi sa clé dans le cache. */
export function assetUrl(path: string, assets: OfflineAsset[] = OFFLINE_ASSETS, base = BASE): string {
  const a = assets.find((x) => x.path === path);
  return a ? `${base}${path}?rev=${a.rev}` : `${base}${path}`;
}

export type OfflineState =
  | { kind: "idle" }
  | { kind: "checking" }
  | { kind: "downloading"; loaded: number; total: number; file: string }
  | { kind: "ready"; total: number }
  | { kind: "error"; loaded: number; total: number; message: string }
  | { kind: "unsupported" };

let state: OfflineState = { kind: "idle" };
const listeners = new Set<() => void>();
export const getOfflineState = (): OfflineState => state;
export function subscribeOffline(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}
function set(s: OfflineState) {
  state = s;
  listeners.forEach((l) => l());
}

type CacheLike = Pick<Cache, "match" | "put" | "keys" | "delete">;
export interface AssetDeps {
  caches?: { open(name: string): Promise<CacheLike> };
  fetch?: typeof fetch;
  assets?: OfflineAsset[];
  base?: string;
  /** Vérifier le SHA-256 de chaque fichier reçu (désactivable dans les tests). */
  verify?: boolean;
}

const TYPES: Record<string, string> = { wasm: "application/wasm", js: "text/javascript", tflite: "application/octet-stream" };

async function sha256Prefix(blob: Blob): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(d), (b) => b.toString(16).padStart(2, "0")).join("").slice(0, 12);
}

class DownloadError extends Error {}

async function download(
  url: string,
  asset: OfflineAsset,
  f: typeof fetch,
  onBytes: (n: number) => void,
): Promise<Blob> {
  const ctrl = new AbortController();
  let last = Date.now();
  const watchdog = setInterval(() => {
    if (Date.now() - last > STALL_MS) ctrl.abort();
  }, 2_000);
  try {
    let res: Response;
    try {
      res = await f(url, { cache: "no-store", signal: ctrl.signal });
    } catch {
      throw new DownloadError(ctrl.signal.aborted ? "connexion bloquée" : "réseau indisponible");
    }
    if (!res.ok) throw new DownloadError(`erreur serveur (HTTP ${res.status})`);
    const type = res.headers.get("Content-Type") || TYPES[asset.path.split(".").pop() ?? ""] || "application/octet-stream";
    if (!res.body) {
      const b = await res.blob();
      onBytes(b.size);
      return new Blob([b], { type });
    }
    const reader = res.body.getReader();
    const chunks: Uint8Array<ArrayBuffer>[] = [];
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        last = Date.now();
        chunks.push(value as Uint8Array<ArrayBuffer>);
        onBytes(value.length);
      }
    } catch {
      throw new DownloadError(ctrl.signal.aborted ? "connexion bloquée (aucune donnée depuis 30 s)" : "connexion interrompue");
    }
    return new Blob(chunks, { type });
  } finally {
    clearInterval(watchdog);
  }
}

let inflight: Promise<boolean> | null = null;

/** Télécharge ce qui manque. Renvoie true si tout est prêt pour le hors ligne. Appels concurrents fusionnés. */
export function ensureOfflineAssets(deps: AssetDeps = {}): Promise<boolean> {
  if (!inflight) {
    inflight = run(deps).finally(() => {
      inflight = null;
    });
  }
  return inflight;
}

async function run(deps: AssetDeps): Promise<boolean> {
  const cs = deps.caches ?? (globalThis as { caches?: AssetDeps["caches"] }).caches;
  const f = deps.fetch ?? globalThis.fetch.bind(globalThis);
  const assets = deps.assets ?? OFFLINE_ASSETS;
  const base = deps.base ?? BASE;
  const verify = deps.verify ?? true;
  if (!cs) {
    set({ kind: "unsupported" });
    return false;
  }
  const total = assets.reduce((s, a) => s + a.bytes, 0);
  if (state.kind !== "downloading") set({ kind: "checking" });
  const cache = await cs.open(ASSET_CACHE);

  let loaded = 0;
  const missing: OfflineAsset[] = [];
  for (const a of assets) {
    if (await cache.match(assetUrl(a.path, assets, base))) loaded += a.bytes;
    else missing.push(a);
  }

  let lastEmit = 0;
  for (const a of missing) {
    const url = assetUrl(a.path, assets, base);
    let got = 0;
    set({ kind: "downloading", loaded, total, file: a.path });
    try {
      const blob = await download(url, a, f, (n) => {
        got += n;
        const now = Date.now();
        if (now - lastEmit > 150) {
          lastEmit = now;
          set({ kind: "downloading", loaded: loaded + Math.min(got, a.bytes), total, file: a.path });
        }
      });
      if (blob.size !== a.bytes) throw new DownloadError(`fichier incomplet (${a.path})`);
      if (verify && (await sha256Prefix(blob)) !== a.rev) throw new DownloadError(`fichier corrompu (${a.path})`);
      await cache.put(url, new Response(blob, { headers: { "Content-Type": blob.type, "Content-Length": String(blob.size) } }));
      loaded += a.bytes;
    } catch (e) {
      const why = e instanceof DownloadError ? e.message : (e as Error).message;
      set({ kind: "error", loaded, total, message: why });
      return false;
    }
  }

  // Ménage : anciennes versions des fichiers (mise à jour de l'app).
  const wanted = new Set(assets.map((a) => assetUrl(a.path, assets, base)));
  for (const req of await cache.keys()) {
    const u = new URL(req.url, "http://x");
    if (!wanted.has(u.pathname + u.search)) await cache.delete(req);
  }
  set({ kind: "ready", total });
  return true;
}

/**
 * Démarre le téléchargement à l'ouverture si le réseau est là, le reprend au retour du réseau,
 * et réessaie automatiquement après une coupure (10 s, 20 s, 40 s… plafond 2 min).
 */
export function startOfflineAssets(): () => void {
  let retry: ReturnType<typeof setTimeout> | null = null;
  let failures = 0;
  const go = async () => {
    if (retry) clearTimeout(retry);
    retry = null;
    if (!navigator.onLine || state.kind === "ready") return;
    if (await ensureOfflineAssets()) {
      failures = 0;
      return;
    }
    failures += 1;
    if (navigator.onLine) retry = setTimeout(() => void go(), Math.min(120_000, 10_000 * 2 ** (failures - 1)));
  };
  const onOnline = () => void go();
  window.addEventListener("online", onOnline);
  // Sans réseau : on vérifie quand même ce qui est déjà en cache (état « prêt » ou non).
  if (navigator.onLine) void go();
  else void checkOnly();
  return () => {
    window.removeEventListener("online", onOnline);
    if (retry) clearTimeout(retry);
  };
}

/** Vérifie la présence des fichiers sans rien télécharger (démarrage hors ligne). */
async function checkOnly(): Promise<void> {
  const cs = (globalThis as { caches?: AssetDeps["caches"] }).caches;
  if (!cs) return set({ kind: "unsupported" });
  const cache = await cs.open(ASSET_CACHE);
  let loaded = 0;
  for (const a of OFFLINE_ASSETS) if (await cache.match(assetUrl(a.path))) loaded += a.bytes;
  const total = OFFLINE_ASSETS.reduce((s, a) => s + a.bytes, 0);
  set(loaded === total ? { kind: "ready", total } : { kind: "error", loaded, total, message: "hors ligne" });
}

export function formatMo(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} Mo`;
}

/** Pour les tests. */
export function __resetOfflineState(): void {
  state = { kind: "idle" };
  inflight = null;
}

import { beforeEach, describe, expect, it, vi } from "vitest";
import { __resetOfflineState, assetUrl, ensureOfflineAssets, getOfflineState, subscribeOffline, type OfflineAsset } from "./assets";

/** Cache en mémoire compatible avec l'API Cache utilisée. */
function memoryCaches() {
  const store = new Map<string, Response>();
  const cache = {
    match: async (k: RequestInfo | URL) => store.get(String(k))?.clone(),
    put: async (k: RequestInfo | URL, r: Response) => void store.set(String(k), r),
    keys: async () => [...store.keys()].map((k) => new Request(new URL(k, "http://x"))),
    delete: async (k: RequestInfo | URL) => store.delete(k instanceof Request ? new URL(k.url).pathname + new URL(k.url).search : String(k)),
  };
  return { store, caches: { open: async () => cache as unknown as Cache } };
}

const ASSETS: OfflineAsset[] = [
  { path: "wasm/a.wasm", bytes: 1000, rev: "aaaaaaaaaaaa" },
  { path: "models/b.tflite", bytes: 500, rev: "bbbbbbbbbbbb" },
];

/** Réponse en flux, découpée en morceaux de 100 octets. */
function streamed(bytes: number): Response {
  let sent = 0;
  const body = new ReadableStream<Uint8Array>({
    pull(ctrl) {
      if (sent >= bytes) return ctrl.close();
      const n = Math.min(100, bytes - sent);
      sent += n;
      ctrl.enqueue(new Uint8Array(n));
    },
  });
  return new Response(body, { status: 200 });
}

beforeEach(() => __resetOfflineState());

describe("téléchargement des fichiers hors ligne", () => {
  it("télécharge tout, publie la progression et finit « prêt »", async () => {
    const { caches, store } = memoryCaches();
    const fetchMock = vi.fn(async (url: string) => streamed(url.includes("a.wasm") ? 1000 : 500));
    const seen: number[] = [];
    const unsub = subscribeOffline(() => {
      const s = getOfflineState();
      if (s.kind === "downloading") seen.push(s.loaded);
    });
    const ok = await ensureOfflineAssets({ caches, fetch: fetchMock as unknown as typeof fetch, assets: ASSETS, base: "/", verify: false });
    unsub();
    expect(ok).toBe(true);
    expect(getOfflineState()).toEqual({ kind: "ready", total: 1500 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(store.has(assetUrl("wasm/a.wasm", ASSETS, "/"))).toBe(true);
    expect(store.get("/wasm/a.wasm?rev=aaaaaaaaaaaa")?.headers.get("Content-Type")).toBe("application/wasm");
    expect(seen.length).toBeGreaterThan(0);
    expect(seen.every((v, i) => i === 0 || v >= seen[i - 1])).toBe(true);
  });

  it("reprend sans retélécharger les fichiers déjà reçus", async () => {
    const { caches } = memoryCaches();
    let fail = true;
    const fetchMock = vi.fn(async (url: string) => {
      if (url.includes("b.tflite") && fail) throw new TypeError("Failed to fetch");
      return streamed(url.includes("a.wasm") ? 1000 : 500);
    });
    const deps = { caches, fetch: fetchMock as unknown as typeof fetch, assets: ASSETS, base: "/", verify: false };
    expect(await ensureOfflineAssets(deps)).toBe(false);
    expect(getOfflineState()).toMatchObject({ kind: "error", loaded: 1000, total: 1500, message: "réseau indisponible" });

    fail = false;
    fetchMock.mockClear();
    expect(await ensureOfflineAssets(deps)).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toContain("b.tflite");
  });

  it("refuse un fichier tronqué", async () => {
    const { caches, store } = memoryCaches();
    const fetchMock = vi.fn(async () => streamed(300));
    const ok = await ensureOfflineAssets({ caches, fetch: fetchMock as unknown as typeof fetch, assets: ASSETS, base: "/", verify: false });
    expect(ok).toBe(false);
    expect(getOfflineState()).toMatchObject({ kind: "error", message: "fichier incomplet (wasm/a.wasm)" });
    expect(store.size).toBe(0);
  });

  it("vérifie l'empreinte SHA-256", async () => {
    const { caches } = memoryCaches();
    const fetchMock = vi.fn(async (url: string) => streamed(url.includes("a.wasm") ? 1000 : 500));
    const ok = await ensureOfflineAssets({ caches, fetch: fetchMock as unknown as typeof fetch, assets: ASSETS, base: "/", verify: true });
    expect(ok).toBe(false);
    expect(getOfflineState()).toMatchObject({ kind: "error", message: "fichier corrompu (wasm/a.wasm)" });
  });

  it("supprime les anciennes versions après une mise à jour", async () => {
    const { caches, store } = memoryCaches();
    store.set("/wasm/a.wasm?rev=ancienne0000", new Response("x"));
    const fetchMock = vi.fn(async (url: string) => streamed(url.includes("a.wasm") ? 1000 : 500));
    await ensureOfflineAssets({ caches, fetch: fetchMock as unknown as typeof fetch, assets: ASSETS, base: "/", verify: false });
    expect([...store.keys()].sort()).toEqual(["/models/b.tflite?rev=bbbbbbbbbbbb", "/wasm/a.wasm?rev=aaaaaaaaaaaa"]);
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { db } from "../db/db";
import { clearDraft, DRAFT_MAX_AGE_MS, loadDraft, POSITION_MAX_AGE_MS, saveDraft } from "./draft";
import { clearExternalPicker, consumeResume, markExternalPicker, RESUME_WINDOW_MS } from "../lib/resume";
import { GeoCapture } from "../geo/geoCapture";

const base = {
  agentId: "agent-a",
  category: "bac_plein" as const,
  volume: "moyen" as const,
  note: "Près du marché",
  correctionRequested: false,
  position: { lat: 12.37, lon: -1.52, accuracyM: 9, timestamp: Date.now(), source: "gps" as const },
  photo: null,
};

beforeEach(async () => {
  await db.delete();
  await db.open();
});

describe("brouillon du signalement", () => {
  it("restaure la saisie, photo floutée comprise", async () => {
    const blob = new Blob([new Uint8Array([0xff, 0xd8, 0xff, 0xd9])], { type: "image/jpeg" });
    const photo = { id: "p1", blob, width: 4, height: 4, sizeBytes: 4, sha256: "a".repeat(64), blur: { detector: "none" as const, autoFailed: true, faces: 0, persons: 0, vehicles: 0, manualMasks: 1 } };
    await saveDraft({ ...base, photo });
    const d = await loadDraft("agent-a");
    expect(d).toMatchObject({ category: "bac_plein", volume: "moyen", note: "Près du marché", position: { accuracyM: 9 } });
    expect(d?.photo?.blob).toBeInstanceOf(Blob);
  });

  it("ignore le brouillon d'un autre agent ou trop ancien, et une position trop vieille", async () => {
    const now = Date.now();
    await saveDraft(base, now);
    expect(await loadDraft("agent-b", now)).toBeNull();
    await saveDraft({ ...base, position: { ...base.position, timestamp: now - POSITION_MAX_AGE_MS - 1 } }, now);
    expect((await loadDraft("agent-a", now))?.position).toBeNull();
    expect(await loadDraft("agent-a", now + DRAFT_MAX_AGE_MS + 1)).toBeNull();
  });

  it("un brouillon vide n'est pas conservé", async () => {
    await saveDraft(base);
    await saveDraft({ ...base, category: null, volume: null, note: "  " });
    expect(await loadDraft("agent-a")).toBeNull();
    await saveDraft(base);
    await clearDraft();
    expect(await loadDraft("agent-a")).toBeNull();
  });
});

describe("reprise après fermeture forcée", () => {
  const store = new Map<string, string>();
  beforeEach(() => {
    store.clear();
    vi.stubGlobal("localStorage", {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
      removeItem: (k: string) => void store.delete(k),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("reprend sans mot de passe si l'app a redémarré pendant le choix de photo (< 3 min)", () => {
    const t = 1_800_000_000_000;
    markExternalPicker("agent-a", t);
    expect(consumeResume("agent-a", t + 60_000)).toBe(true);
    expect(consumeResume("agent-a", t + 60_000)).toBe(false); // consommée
  });

  it("refuse si trop tard, autre agent, ou si l'app avait survécu (marque effacée)", () => {
    const t = 1_800_000_000_000;
    markExternalPicker("agent-a", t);
    expect(consumeResume("agent-a", t + RESUME_WINDOW_MS + 1)).toBe(false);
    markExternalPicker("agent-a", t);
    expect(consumeResume("agent-b", t + 1000)).toBe(false);
    markExternalPicker("agent-a", t);
    clearExternalPicker();
    expect(consumeResume("agent-a", t + 1000)).toBe(false);
  });
});

describe("GPS repris du brouillon", () => {
  it("garde la position restaurée tant que la recherche ne trouve pas mieux", () => {
    let ok: PositionCallback | null = null;
    const geo = { watchPosition: vi.fn((s: PositionCallback) => ((ok = s), 1)), clearWatch: vi.fn() };
    const cap = new GeoCapture(() => undefined, geo);
    cap.start();
    cap.seed({ lat: 12.37, lon: -1.52, accuracyM: 20, timestamp: Date.now(), source: "gps" });
    expect(cap.state.best?.accuracyM).toBe(20);
    ok!({ coords: { latitude: 12.37, longitude: -1.52, accuracy: 35 }, timestamp: Date.now() } as GeolocationPosition);
    expect(cap.state.best?.accuracyM).toBe(20);
    ok!({ coords: { latitude: 12.37, longitude: -1.52, accuracy: 7 }, timestamp: Date.now() } as GeolocationPosition);
    expect(cap.state.best?.accuracyM).toBe(7);
    cap.stop();
  });
});

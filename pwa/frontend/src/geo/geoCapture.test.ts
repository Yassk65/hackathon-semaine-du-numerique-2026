import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GeoCapture, type GeoState } from "./geoCapture";
import { buildReport, computePositionStatus } from "../report/build";

function fakeGeo() {
  let ok: PositionCallback | null = null;
  let err: PositionErrorCallback | null | undefined = null;
  const geo = {
    watchPosition: vi.fn((s: PositionCallback, e?: PositionErrorCallback | null) => {
      ok = s;
      err = e;
      return 7;
    }),
    clearWatch: vi.fn(),
  };
  const emit = (accuracy: number, ts = Date.now()) =>
    ok?.({ coords: { latitude: 12.37, longitude: -1.52, accuracy }, timestamp: ts } as GeolocationPosition);
  const fail = (code: number) => err?.({ code, message: "" } as GeolocationPositionError);
  return { geo, emit, fail };
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("GeoCapture", () => {
  it("garde la meilleure précision et s'arrête à ±15 m", () => {
    const f = fakeGeo();
    const states: GeoState[] = [];
    const cap = new GeoCapture((s) => states.push(s), f.geo);
    cap.start();
    expect(f.geo.watchPosition).toHaveBeenCalledWith(expect.any(Function), expect.any(Function), {
      enableHighAccuracy: true,
      maximumAge: 0,
      timeout: 30000,
    });
    f.emit(60);
    f.emit(25);
    f.emit(40); // moins bon : ignoré
    expect(cap.state.best?.accuracyM).toBe(25);
    expect(cap.state.status).toBe("searching");
    f.emit(12, 1_700_000_000_123);
    expect(cap.state.status).toBe("done");
    expect(cap.state.best).toMatchObject({ accuracyM: 12, timestamp: 1_700_000_000_123, source: "gps" });
    expect(f.geo.clearWatch).toHaveBeenCalledWith(7);
  });

  it("prend la meilleure position après 30 s", () => {
    const f = fakeGeo();
    const cap = new GeoCapture(() => undefined, f.geo);
    cap.start();
    f.emit(45);
    vi.advanceTimersByTime(30_000);
    expect(cap.state.status).toBe("done");
    expect(cap.state.best?.accuracyM).toBe(45);
  });

  it("GPS refusé : statut denied, rapport sans position à corriger", () => {
    const f = fakeGeo();
    const cap = new GeoCapture(() => undefined, f.geo);
    cap.start();
    f.fail(1);
    expect(cap.state.status).toBe("denied");
    const r = buildReport(
      { category: "autre", volumeEstimate: "faible", note: "", position: cap.state.best, correctionRequested: false, photo: null },
      { agentId: "a", displayName: "A", deviceId: "d" },
    );
    expect(r).toMatchObject({ lat: null, lon: null, accuracyM: null, positionSource: "none", positionStatus: "a_corriger" });
  });

  it("pas de GPS sur l'appareil : indisponible", () => {
    const cap = new GeoCapture(() => undefined, undefined);
    cap.start();
    expect(cap.state.status).toBe("unavailable");
  });

  it("statut de position : ok <= 30 m, imprecise au-delà, a_corriger si demandé", () => {
    const p = { lat: 1, lon: 1, accuracyM: 30, timestamp: 1, source: "gps" as const };
    expect(computePositionStatus(p, false)).toBe("ok");
    expect(computePositionStatus({ ...p, accuracyM: 31 }, false)).toBe("imprecise");
    expect(computePositionStatus(p, true)).toBe("a_corriger");
    expect(computePositionStatus(null, false)).toBe("a_corriger");
  });
});

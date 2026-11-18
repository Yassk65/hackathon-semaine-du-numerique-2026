import type { CapturedPosition } from "../report/build";

export type GeoStatus = "idle" | "searching" | "done" | "denied" | "unavailable";

export interface GeoState {
  status: GeoStatus;
  best: CapturedPosition | null;
  startedAt: number | null;
  message?: string;
}

export const GOOD_ENOUGH_M = 15;
export const MAX_WAIT_MS = 30_000;

type GeoLike = Pick<Geolocation, "watchPosition" | "clearWatch">;

/**
 * Suit la position (watchPosition haute précision), garde la meilleure précision,
 * s'arrête dès ±15 m, sinon garde la meilleure au bout de 30 s. Fonctionne hors ligne (GNSS).
 */
export class GeoCapture {
  private watchId: number | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  state: GeoState = { status: "idle", best: null, startedAt: null };

  constructor(
    private readonly onChange: (s: GeoState) => void,
    private readonly geo: GeoLike | undefined = typeof navigator !== "undefined" ? navigator.geolocation : undefined,
    private readonly maxWaitMs = MAX_WAIT_MS,
  ) {}

  private set(patch: Partial<GeoState>) {
    this.state = { ...this.state, ...patch };
    this.onChange(this.state);
  }

  start(): void {
    this.clear();
    if (!this.geo) {
      this.set({ status: "unavailable", best: null, startedAt: null, message: "Cet appareil ne fournit pas de GPS." });
      return;
    }
    this.set({ status: "searching", best: null, startedAt: Date.now(), message: undefined });
    try {
      this.watchId = this.geo.watchPosition(
        (p) => this.onPosition(p),
        (e) => this.onError(e),
        { enableHighAccuracy: true, maximumAge: 0, timeout: this.maxWaitMs },
      );
    } catch {
      this.finish("unavailable", "GPS indisponible.");
      return;
    }
    this.timer = setTimeout(() => this.finish(), this.maxWaitMs);
  }

  /** Arrête la recherche et garde la meilleure position obtenue. */
  finish(status?: GeoStatus, message?: string): void {
    if (this.state.status !== "searching" && !status) return;
    this.clear();
    const final = status ?? (this.state.best ? "done" : "unavailable");
    this.set({
      status: final,
      message: message ?? (final === "unavailable" ? "Aucune position obtenue en 30 s." : this.state.message),
    });
  }

  stop(): void {
    this.clear();
  }

  /**
   * Position reprise d'un brouillon (app fermée par Android pendant la photo) : gardée si elle est
   * meilleure que ce que la recherche en cours a trouvé ; la recherche continue pour l'améliorer.
   */
  seed(pos: CapturedPosition): void {
    const best = this.state.best;
    if (best && (best.accuracyM ?? Infinity) <= (pos.accuracyM ?? Infinity)) return;
    this.set({
      best: pos,
      status: this.state.status === "searching" ? "searching" : "done",
      message: this.state.status === "searching" ? this.state.message : undefined,
    });
  }

  private clear() {
    if (this.watchId != null && this.geo) this.geo.clearWatch(this.watchId);
    this.watchId = null;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  private onPosition(p: GeolocationPosition) {
    if (this.state.status !== "searching") return;
    const c: CapturedPosition = {
      lat: p.coords.latitude,
      lon: p.coords.longitude,
      accuracyM: Number.isFinite(p.coords.accuracy) ? p.coords.accuracy : null,
      timestamp: p.timestamp,
      source: "gps",
    };
    const best = this.state.best;
    if (!best || (c.accuracyM ?? Infinity) < (best.accuracyM ?? Infinity)) this.set({ best: c, message: undefined });
    if (c.accuracyM != null && c.accuracyM <= GOOD_ENOUGH_M) this.finish("done");
  }

  private onError(e: GeolocationPositionError) {
    if (e.code === 1) {
      this.finish("denied", "Accès à la position refusé.");
      return;
    }
    // POSITION_UNAVAILABLE ou TIMEOUT : on continue jusqu'à la fin des 30 s.
    this.set({ message: e.code === 3 ? "Signal GPS faible…" : "Position momentanément indisponible…" });
  }
}

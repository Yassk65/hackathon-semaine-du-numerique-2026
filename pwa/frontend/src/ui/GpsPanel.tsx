import { useEffect, useState } from "react";
import type { GeoState } from "../geo/geoCapture";
import { computePositionStatus } from "../report/build";
import { POSITION_STATUS_LABELS } from "./labels";

interface Props {
  state: GeoState;
  onRestart: () => void;
  correctionRequested: boolean;
  onCorrectionChange: (v: boolean) => void;
}

function useElapsed(startedAt: number | null, running: boolean): number {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, [running]);
  return startedAt ? Math.max(0, Math.floor((now - startedAt) / 1000)) : 0;
}

export function GpsPanel({ state, onRestart, correctionRequested, onCorrectionChange }: Props) {
  const searching = state.status === "searching";
  const elapsed = useElapsed(state.startedAt, searching);
  const best = state.best;
  const posStatus = computePositionStatus(best, correctionRequested);

  return (
    <section className="card" aria-labelledby="gps-title">
      <h2 id="gps-title">Position GPS</h2>
      <div className="gps" aria-live="polite">
        {searching && <span className="spinner" aria-hidden="true" />}
        <div style={{ flex: 1 }}>
          {best ? (
            <div className="acc">±{Math.round(best.accuracyM ?? 0)} m</div>
          ) : (
            <div className="acc">{searching ? "…" : "—"}</div>
          )}
          <div className="muted">
            {searching && `Recherche en cours (${elapsed} s / 30 s)`}
            {state.status === "done" && "Position retenue"}
            {state.status === "denied" && "GPS refusé : le signalement sera enregistré sans position (à corriger)."}
            {state.status === "unavailable" &&
              (best ? "Position retenue" : "GPS indisponible : le signalement sera enregistré sans position (à corriger).")}
            {state.message && searching && ` – ${state.message}`}
          </div>
        </div>
        {!searching && (
          <button type="button" className="btn small secondary" style={{ width: "auto" }} onClick={onRestart}>
            Relancer
          </button>
        )}
      </div>
      <p style={{ margin: "8px 0 0" }}>
        <span className={`state ${posStatus === "ok" ? "synced" : posStatus === "imprecise" ? "pending" : "to_fix"}`}>
          {POSITION_STATUS_LABELS[posStatus]}
        </span>
      </p>
      {state.status === "denied" && (
        <p className="muted" style={{ marginBottom: 0 }}>
          Pour l'activer : réglages du navigateur → Autorisations du site → Position.
        </p>
      )}
      <label style={{ display: "flex", gap: 10, alignItems: "center", marginTop: 10, fontWeight: 600 }}>
        <input
          type="checkbox"
          checked={correctionRequested}
          onChange={(e) => onCorrectionChange(e.target.checked)}
          style={{ width: 26, height: 26 }}
        />
        Position fausse : à corriger plus tard
      </label>
    </section>
  );
}

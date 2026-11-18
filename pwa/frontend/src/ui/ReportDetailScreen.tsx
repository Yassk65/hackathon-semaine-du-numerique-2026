import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { useLiveQuery } from "dexie-react-hooks";
import { useAgent } from "../auth/AgentContext";
import { db } from "../db/db";
import { useOnline } from "../lib/useOnline";
import { retryNow } from "../sync/engine";
import { syncNow } from "../sync/triggers";
import {
  CATEGORY_LABELS,
  DISPLAY_STATE_LABELS,
  POSITION_STATUS_LABELS,
  SERVER_STATUS_LABELS,
  VOLUME_LABELS,
  displayState,
  formatDateTime,
  formatTime,
} from "./labels";

const FLAG_LABELS: Record<string, string> = {
  position_absente: "Position absente",
  hors_zone: "Hors de la zone de travail",
  precision_faible: "Précision faible (> 50 m)",
  doublon_probable: "Doublon probable (autre signalement à moins de 30 m)",
  horloge_decalee: "Horloge du téléphone en avance",
  appareil_different: "Appareil différent de celui de la connexion",
};

/** Aperçu de la photo floutée tant qu'elle est encore stockée localement. */
function LocalPhoto({ photoId }: { photoId: string }) {
  const photo = useLiveQuery(() => db.photos.get(photoId), [photoId]);
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!photo?.blob) return;
    const u = URL.createObjectURL(photo.blob);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [photo]);
  if (!photo) return <p className="muted">Photo envoyée (copie locale supprimée).</p>;
  return url ? <img className="thumb" src={url} alt="Photo floutée du signalement" /> : null;
}

export function ReportDetailScreen() {
  const { id = "" } = useParams();
  const agent = useAgent();
  const online = useOnline();
  const report = useLiveQuery(async () => (await db.reports.get(id)) ?? null, [id], "loading" as const);
  const [busy, setBusy] = useState(false);

  if (report === "loading" || report === null) {
    return (
      <main>
        <p className="muted">{report === null ? "Signalement introuvable." : "Chargement…"}</p>
      </main>
    );
  }
  if (report.agentId !== agent.agentId) {
    return (
      <main>
        <p className="muted">Ce signalement appartient à un autre agent.</p>
      </main>
    );
  }

  const st = displayState(report, online);

  const reportId = report.id;
  async function retry() {
    setBusy(true);
    try {
      await retryNow(reportId);
      await syncNow();
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <section className="card">
        <h2>{CATEGORY_LABELS[report.category]}</h2>
        <p style={{ marginTop: 0, display: "flex", gap: 6, flexWrap: "wrap" }}>
          <span className={`state ${st}`} data-testid="sync-state">
            {DISPLAY_STATE_LABELS[st]}
          </span>
          {report.serverStatus && <span className="state synced">{SERVER_STATUS_LABELS[report.serverStatus]}</span>}
        </p>
        {report.lastError && report.syncState !== "synced" && (
          <p className="error-text" role="alert">
            Motif : {report.lastError}
          </p>
        )}
        {report.syncState === "error" && report.nextRetryAt ? (
          <p className="muted">
            Nouvel essai automatique vers {formatTime(report.nextRetryAt)} (tentative {report.attempts}).
          </p>
        ) : null}
        {report.syncState === "error" && (
          <button type="button" className="btn" onClick={retry} disabled={busy || !online}>
            {busy ? "Envoi…" : online ? "Réessayer" : "Réessayer (hors ligne)"}
          </button>
        )}
        {report.syncState === "to_fix" && (
          <p className="muted">Le serveur a refusé ce signalement. Montrez ce motif à votre superviseur.</p>
        )}
      </section>

      {report.photoId && (
        <section className="card">
          <h2>Photo</h2>
          <LocalPhoto photoId={report.photoId} />
        </section>
      )}

      <section className="card">
        <dl className="kv">
          <dt>Créé le</dt>
          <dd>{formatDateTime(report.createdAt)}</dd>
          <dt>Volume</dt>
          <dd>{VOLUME_LABELS[report.volumeEstimate]}</dd>
          {report.note && (
            <>
              <dt>Note</dt>
              <dd>{report.note}</dd>
            </>
          )}
          <dt>Position</dt>
          <dd>
            {report.lat != null && report.lon != null
              ? `${report.lat.toFixed(6)}, ${report.lon.toFixed(6)}${report.accuracyM != null ? ` (±${Math.round(report.accuracyM)} m)` : ""}`
              : "Aucune"}
          </dd>
          <dt>État position</dt>
          <dd>{POSITION_STATUS_LABELS[report.positionStatus]}</dd>
          {report.positionTimestamp && (
            <>
              <dt>Heure GPS</dt>
              <dd>{formatDateTime(report.positionTimestamp)}</dd>
            </>
          )}
          {report.syncedAt && (
            <>
              <dt>Envoyé le</dt>
              <dd>{formatDateTime(report.syncedAt)}</dd>
            </>
          )}
          {report.serverFlags && report.serverFlags.length > 0 && (
            <>
              <dt>Remarques</dt>
              <dd>{report.serverFlags.map((f) => FLAG_LABELS[f] ?? f).join(" · ")}</dd>
            </>
          )}
          <dt>Identifiant</dt>
          <dd style={{ fontSize: "0.8rem" }}>{report.id}</dd>
        </dl>
      </section>
    </main>
  );
}

import { ensureOfflineAssets, formatMo } from "../offline/assets";
import { useOfflineState } from "../offline/useOfflineState";
import { useOnline } from "../lib/useOnline";

/** Progression du téléchargement des fichiers de floutage (~20 Mo) nécessaires hors ligne. */
export function OfflineBanner() {
  const s = useOfflineState();
  const online = useOnline();

  if (s.kind === "downloading") {
    const pct = s.total ? Math.floor((s.loaded / s.total) * 100) : 0;
    return (
      <div className="offline-banner" role="status" aria-live="polite" data-testid="offline-progress">
        <div>
          <strong>Préparation du mode hors ligne… {pct} %</strong>
          <span className="muted">
            {" "}
            {formatMo(s.loaded)} / {formatMo(s.total)}
          </span>
        </div>
        <progress max={s.total} value={s.loaded} aria-label="Téléchargement des fichiers hors ligne" />
        <div className="muted">Gardez l'application ouverte. L'envoi des signalements fonctionne déjà.</div>
      </div>
    );
  }
  if (s.kind === "error") {
    return (
      <div className="offline-banner warn" role="alert">
        <div>
          <strong>Mode hors ligne incomplet</strong>
          <span className="muted">
            {" "}
            {formatMo(s.loaded)} / {formatMo(s.total)}
          </span>
        </div>
        <progress max={s.total} value={s.loaded} />
        <div>
          {online
            ? `Téléchargement interrompu (${s.message}). Nouvel essai automatique dans quelques secondes ; les fichiers déjà reçus sont gardés.`
            : "Pas de réseau : le floutage automatique sera prêt après le téléchargement. Les autres fonctions marchent."}
        </div>
        {online && (
          <button type="button" className="btn small" onClick={() => void ensureOfflineAssets()}>
            Reprendre le téléchargement
          </button>
        )}
      </div>
    );
  }
  return null;
}

/** Petit indicateur « prêt hors ligne » (accueil). */
export function OfflineReadyBadge() {
  const s = useOfflineState();
  if (s.kind !== "ready") return null;
  return (
    <p className="ok-text center" style={{ margin: 0 }} data-testid="offline-ready">
      ✓ Prêt hors ligne (floutage compris)
    </p>
  );
}

import { useRegisterSW } from "virtual:pwa-register/react";

/**
 * Enregistre le service worker. Une nouvelle version attend l'accord de l'agent :
 * on n'interrompt jamais un signalement en cours. La base locale n'est pas touchée
 * (les migrations Dexie se font par `version(n)` au prochain chargement).
 */
export function UpdateBanner() {
  const {
    needRefresh: [needRefresh, setNeedRefresh],
    updateServiceWorker,
  } = useRegisterSW({
    onRegisteredSW(_url, reg) {
      // Vérifier une mise à jour toutes les heures si l'app reste ouverte.
      if (reg) setInterval(() => void reg.update().catch(() => undefined), 3600_000);
    },
  });

  if (!needRefresh) return null;
  return (
    <div className="banner" role="status">
      Nouvelle version disponible.
      <button
        type="button"
        className="btn small"
        style={{ width: "auto" }}
        onClick={() => {
          // Recharge dès que la nouvelle version contrôle la page (y compris après une 1re visite).
          navigator.serviceWorker?.addEventListener("controllerchange", () => window.location.reload(), { once: true });
          void updateServiceWorker(true);
        }}
      >
        Mettre à jour
      </button>
      <button type="button" className="btn small ghost" style={{ width: "auto" }} onClick={() => setNeedRefresh(false)}>
        Plus tard
      </button>
    </div>
  );
}

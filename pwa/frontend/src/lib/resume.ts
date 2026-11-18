/**
 * Reprise après une fermeture forcée par Android pendant le choix d'une photo (galerie ou
 * appareil photo du téléphone). Juste avant d'ouvrir le sélecteur, on note l'heure ; si la page
 * redémarre dans les 3 minutes, l'app revient sur le signalement en cours SANS redemander le mot de
 * passe (comme si le verrouillage pour inactivité, 5 min, n'était pas encore passé).
 * localStorage : écriture synchrone, garantie avant que le téléphone ne ferme l'app.
 */
const KEY = "laabal.externalPicker";
export const RESUME_WINDOW_MS = 3 * 60_000;

interface Mark {
  agentId: string;
  at: number;
}

function storage(): Storage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

export function markExternalPicker(agentId: string, now = Date.now()): void {
  storage()?.setItem(KEY, JSON.stringify({ agentId, at: now } satisfies Mark));
}

export function clearExternalPicker(): void {
  storage()?.removeItem(KEY);
}

/** true si la page a redémarré pendant un choix de photo récent de cet agent. Consomme la marque. */
export function consumeResume(agentId: string, now = Date.now()): boolean {
  const s = storage();
  const raw = s?.getItem(KEY);
  if (!raw) return false;
  s?.removeItem(KEY);
  try {
    const m = JSON.parse(raw) as Mark;
    return m.agentId === agentId && now - m.at >= 0 && now - m.at <= RESUME_WINDOW_MS;
  } catch {
    return false;
  }
}

/** Une marque récente existe-t-elle (sans la consommer) ? */
export function hasPendingResume(now = Date.now()): boolean {
  const raw = storage()?.getItem(KEY);
  if (!raw) return false;
  try {
    return now - (JSON.parse(raw) as Mark).at <= RESUME_WINDOW_MS;
  } catch {
    return false;
  }
}

/** Accès HTTP à l'API. En dev/preview, `/api` est relayé par le proxy Vite (même origine). */
export const API_BASE = ((import.meta.env.VITE_API_BASE as string | undefined) ?? "").replace(/\/$/, "");

export class NetworkError extends Error {
  constructor(message = "Réseau indisponible") {
    super(message);
    this.name = "NetworkError";
  }
}

export async function apiFetch(path: string, init: RequestInit = {}, timeoutMs = 20_000): Promise<Response> {
  const signal = init.signal ?? (typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(timeoutMs) : undefined);
  try {
    return await fetch(API_BASE + path, { ...init, signal, cache: "no-store" });
  } catch (e) {
    const name = (e as Error)?.name;
    throw new NetworkError(name === "TimeoutError" || name === "AbortError" ? "Délai dépassé" : "Réseau indisponible");
  }
}

const DETAIL_FR: Record<string, string> = {
  identifiants_invalides: "Identifiant ou mot de passe incorrect.",
  agent_desactive: "Ce compte agent est désactivé. Contactez votre superviseur.",
  trop_de_tentatives: "Trop de tentatives. Réessayez plus tard.",
  jeton_expire: "Session expirée.",
  jeton_invalide: "Session invalide.",
  refresh_expire: "Session expirée : reconnectez-vous.",
  refresh_revoque: "Session révoquée : reconnectez-vous.",
  refresh_invalide: "Session invalide : reconnectez-vous.",
};

/** Message d'erreur lisible à partir d'une réponse non-2xx. */
export async function readError(res: Response): Promise<string> {
  let detail = "";
  try {
    const body = (await res.clone().json()) as { detail?: unknown };
    if (typeof body.detail === "string") detail = body.detail;
    else if (body.detail) detail = JSON.stringify(body.detail);
  } catch {
    /* corps non JSON */
  }
  if (detail && DETAIL_FR[detail]) return DETAIL_FR[detail];
  return detail ? `${detail} (HTTP ${res.status})` : `Erreur serveur (HTTP ${res.status})`;
}

export async function readDetailCode(res: Response): Promise<string | null> {
  try {
    const body = (await res.clone().json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : null;
  } catch {
    return null;
  }
}

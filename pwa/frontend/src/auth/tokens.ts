/**
 * Jetons par agent. Le rapport garde son agentId ; la synchro utilise les jetons de CET agent :
 * - agent courant : ligne `current` de la table session ;
 * - agent précédent sur le même appareil : ligne `agent:<id>` (conservée pour ses rapports en attente).
 * Aucun jeton disponible -> le rapport reste en attente.
 */
import { apiFetch, readDetailCode, NetworkError } from "../api/client";
import { db, updateAgentTokens, updateCurrentSession } from "../db/db";
import { setMeta } from "../db/meta";
import type { AgentSession, AgentTokens } from "../db/types";
import { withLock } from "../lib/mutex";

export interface TokenSet {
  agentId: string;
  accessToken: string;
  accessExpiresAt: number;
  refreshToken: string;
  refreshExpiresAt: number;
}

export interface ServerTokens extends TokenSet {
  username: string;
  displayName: string;
  role: AgentSession["role"];
  serverTime: number;
}

const ACCESS_MARGIN_MS = 30_000;

export class AuthRequiredError extends Error {
  constructor(public agentId: string, message = "Reconnexion de l'agent requise") {
    super(message);
    this.name = "AuthRequiredError";
  }
}

export class ServerError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ServerError";
  }
}

export async function getTokens(agentId: string): Promise<TokenSet | null> {
  const cur = (await db.session.get("current")) as AgentSession | undefined;
  if (cur && cur.agentId === agentId) return pick(cur);
  const other = (await db.session.get(`agent:${agentId}`)) as AgentTokens | undefined;
  return other ? pick(other) : null;
}

/** Agents pour lesquels des jetons sont disponibles sur cet appareil. */
export async function agentsWithTokens(): Promise<Set<string>> {
  const rows = await db.session.toArray();
  return new Set(rows.map((r) => r.agentId));
}

function pick(s: TokenSet): TokenSet {
  return {
    agentId: s.agentId,
    accessToken: s.accessToken,
    accessExpiresAt: s.accessExpiresAt,
    refreshToken: s.refreshToken,
    refreshExpiresAt: s.refreshExpiresAt,
  };
}

async function storeTokens(t: ServerTokens): Promise<void> {
  const now = Date.now();
  await db.transaction("rw", db.session, async () => {
    const cur = (await db.session.get("current")) as AgentSession | undefined;
    const fields = {
      accessToken: t.accessToken,
      accessExpiresAt: t.accessExpiresAt,
      refreshToken: t.refreshToken,
      refreshExpiresAt: t.refreshExpiresAt,
    };
    if (cur && cur.agentId === t.agentId) {
      await updateCurrentSession({ ...fields, displayName: t.displayName, role: t.role, lastOnlineCheckAt: now });
    } else {
      const key = `agent:${t.agentId}` as const;
      if (await db.session.get(key)) await updateAgentTokens(key, fields);
    }
  });
}

/**
 * Le serveur refuse durablement cet agent (refresh 401, compte désactivé) :
 * on efface ses jetons. Les rapports restent en file jusqu'à la reconnexion du même agent.
 */
export async function dropAgentTokens(agentId: string, reason: string): Promise<void> {
  await db.transaction("rw", db.session, db.meta, async () => {
    const cur = (await db.session.get("current")) as AgentSession | undefined;
    if (cur && cur.agentId === agentId) {
      await db.session.delete("current");
      await setMeta("sessionEnded", { agentId, username: cur.username, reason, at: Date.now() });
    }
    await db.session.delete(`agent:${agentId}`);
  });
}

/** Rafraîchit les jetons d'un agent (rotation). Sérialisé par un verrou partagé. */
export async function refreshTokens(agentId: string, failedAccessToken?: string): Promise<TokenSet> {
  return withLock(`laabal-refresh-${agentId}`, async () => {
    const t = await getTokens(agentId);
    if (!t) throw new AuthRequiredError(agentId);
    // Un autre contexte (onglet, service worker) vient peut-être de tourner les jetons.
    if (failedAccessToken && t.accessToken !== failedAccessToken && t.accessExpiresAt - ACCESS_MARGIN_MS > Date.now()) {
      return t;
    }
    if (t.refreshExpiresAt <= Date.now()) {
      await dropAgentTokens(agentId, "refresh_expire");
      throw new AuthRequiredError(agentId, "Session expirée : reconnexion requise");
    }
    const deviceId = (await db.meta.get("deviceId"))?.value as string;
    const res = await apiFetch("/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refreshToken: t.refreshToken, deviceId }),
    });
    if (res.status === 401 || res.status === 403) {
      const code = (await readDetailCode(res)) ?? "refresh_refuse";
      await dropAgentTokens(agentId, code);
      throw new AuthRequiredError(agentId, code === "agent_desactive" ? "Compte agent désactivé" : "Session expirée : reconnexion requise");
    }
    if (!res.ok) throw new ServerError(res.status, `Rafraîchissement impossible (HTTP ${res.status})`);
    const data = (await res.json()) as ServerTokens;
    await storeTokens(data);
    return pick(data);
  });
}

/** Jeton d'accès valide pour cet agent (rafraîchi si nécessaire). */
export async function getValidAccessToken(agentId: string): Promise<string> {
  const t = await getTokens(agentId);
  if (!t) throw new AuthRequiredError(agentId);
  if (t.accessExpiresAt - ACCESS_MARGIN_MS > Date.now()) return t.accessToken;
  return (await refreshTokens(agentId, t.accessToken)).accessToken;
}

/**
 * Requête authentifiée pour un agent donné : 401 -> refresh puis UN seul nouvel essai.
 * Lève AuthRequiredError si l'agent doit se reconnecter, NetworkError si le réseau manque.
 */
export async function authedFetch(agentId: string, path: string, init: RequestInit = {}, timeoutMs?: number): Promise<Response> {
  const send = (token: string) =>
    apiFetch(path, { ...init, headers: { ...(init.headers as Record<string, string>), Authorization: `Bearer ${token}` } }, timeoutMs);
  let token = await getValidAccessToken(agentId);
  let res = await send(token);
  if (res.status === 401) {
    const code = await readDetailCode(res);
    if (code === "agent_desactive") {
      await dropAgentTokens(agentId, code);
      throw new AuthRequiredError(agentId, "Compte agent désactivé");
    }
    token = (await refreshTokens(agentId, token)).accessToken;
    res = await send(token);
    if (res.status === 401) {
      await dropAgentTokens(agentId, (await readDetailCode(res)) ?? "jeton_refuse");
      throw new AuthRequiredError(agentId);
    }
  }
  if (res.ok) void touchOnlineCheck(agentId);
  return res;
}

/**
 * Vérification en ligne périodique de l'agent courant (au plus une fois par heure) :
 * prolonge la fenêtre de 14 jours du déverrouillage hors ligne et détecte un compte désactivé.
 */
export async function checkOnlineIfDue(maxAgeMs = 3600_000): Promise<void> {
  const cur = (await db.session.get("current")) as AgentSession | undefined;
  if (!cur || !navigator.onLine || Date.now() - cur.lastOnlineCheckAt < maxAgeMs) return;
  try {
    await refreshTokens(cur.agentId);
  } catch {
    /* réseau absent : on réessaiera ; AuthRequiredError : la session a déjà été effacée */
  }
}

/** Toute réponse authentifiée réussie prouve que le compte est encore valide en ligne. */
async function touchOnlineCheck(agentId: string): Promise<void> {
  const cur = (await db.session.get("current")) as AgentSession | undefined;
  if (cur && cur.agentId === agentId && Date.now() - cur.lastOnlineCheckAt > 60_000) {
    await updateCurrentSession({ lastOnlineCheckAt: Date.now() });
  }
}

export { NetworkError };

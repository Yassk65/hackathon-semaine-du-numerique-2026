import { apiFetch, readDetailCode, readError } from "../api/client";
import { db, updateCurrentSession } from "../db/db";
import { getDeviceId } from "../db/meta";
import type { AgentSession, AgentTokens } from "../db/types";
import { afterFailure, afterSuccess, FAILS_BEFORE_RELOGIN, unlockAvailability, type UnlockAvailability } from "./lockPolicy";
import type { ServerTokens } from "./tokens";
import { checkPassword, createVerifier } from "./verifier";

export async function getCurrentSession(): Promise<AgentSession | undefined> {
  return (await db.session.get("current")) as AgentSession | undefined;
}

export class LoginError extends Error {
  constructor(message: string, public code: string | null = null, public retryAfterS?: number) {
    super(message);
    this.name = "LoginError";
  }
}

export interface LoginOptions {
  /** Forcer un nombre d'itérations PBKDF2 (tests). Par défaut : calibré sur l'appareil. */
  iterations?: number;
  onStep?: (step: "server" | "verifier") => void;
}

/** Première connexion (ou reconnexion) : réseau obligatoire. */
export async function loginOnline(username: string, password: string, opts: LoginOptions = {}): Promise<AgentSession> {
  const deviceId = await getDeviceId();
  opts.onStep?.("server");
  let res: Response;
  try {
    res = await apiFetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: username.trim(), password, deviceId }),
    });
  } catch {
    throw new LoginError("Connexion au serveur impossible. Vérifiez le réseau.", "network");
  }
  if (!res.ok) {
    const retry = Number(res.headers.get("Retry-After")) || undefined;
    let msg = await readError(res);
    if (res.status === 429 && retry) msg = `Trop de tentatives. Réessayez dans ${Math.ceil(retry / 60)} min.`;
    if (res.status === 422) msg = "Identifiant ou mot de passe invalide.";
    throw new LoginError(msg, await readDetailCode(res), retry);
  }
  const data = (await res.json()) as ServerTokens;

  // Vérificateur local PBKDF2 (calibré ~650 ms). Le mot de passe n'est jamais stocké.
  opts.onStep?.("verifier");
  const verifier = await createVerifier(password, opts.iterations);
  const session: AgentSession = {
    key: "current",
    agentId: data.agentId,
    displayName: data.displayName,
    username: data.username,
    role: data.role,
    deviceId,
    accessToken: data.accessToken,
    accessExpiresAt: data.accessExpiresAt,
    refreshToken: data.refreshToken,
    refreshExpiresAt: data.refreshExpiresAt,
    ...verifier,
    failedAttempts: 0,
    lockedUntil: null,
    lastOnlineCheckAt: Date.now(),
  };

  await db.transaction("rw", db.session, db.meta, async () => {
    const prev = (await db.session.get("current")) as AgentSession | undefined;
    if (prev && prev.agentId !== session.agentId) {
      // Autre agent sur le même appareil : on garde les jetons du premier pour envoyer
      // SES rapports en attente (jamais supprimés). Son vérificateur local est retiré.
      const keep: AgentTokens = {
        key: `agent:${prev.agentId}`,
        agentId: prev.agentId,
        displayName: prev.displayName,
        accessToken: prev.accessToken,
        accessExpiresAt: prev.accessExpiresAt,
        refreshToken: prev.refreshToken,
        refreshExpiresAt: prev.refreshExpiresAt,
      };
      await db.session.put(keep);
    }
    await db.session.delete(`agent:${session.agentId}`);
    await db.session.put(session);
    await db.meta.delete("sessionEnded");
  });
  return session;
}

export type UnlockResult =
  | { ok: true; session: AgentSession }
  | { ok: false; reason: "no_session" }
  | { ok: false; reason: "wrong_password"; failedAttempts: number; lockedUntil: number | null }
  | Exclude<UnlockAvailability, { ok: true }>;

/** Déverrouillage hors ligne : recalcul PBKDF2 local, aucun appel réseau. */
export async function unlockOffline(password: string, now: () => number = Date.now): Promise<UnlockResult> {
  const s = await getCurrentSession();
  if (!s) return { ok: false, reason: "no_session" };
  const avail = unlockAvailability(s, now());
  if (!avail.ok) return avail;

  const good = await checkPassword(password, s);
  if (good) {
    const patch = afterSuccess();
    await updateCurrentSession(patch);
    return { ok: true, session: { ...s, ...patch } };
  }
  // Relire l'état (un autre essai a pu être compté entre-temps) puis incrémenter.
  const fresh = (await getCurrentSession()) ?? s;
  const patch = afterFailure(fresh, now());
  await updateCurrentSession(patch);
  if (patch.failedAttempts >= FAILS_BEFORE_RELOGIN) return { ok: false, reason: "too_many_failures" };
  return { ok: false, reason: "wrong_password", ...patch };
}

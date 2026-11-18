import type { AgentSession } from "../db/types";

export const FAILS_BEFORE_LOCK = 5;
export const FAILS_BEFORE_RELOGIN = 10;
export const BASE_LOCK_MS = 30_000;
export const MAX_LOCK_MS = 60 * 60_000;
export const OFFLINE_UNLOCK_MAX_AGE_MS = 14 * 24 * 3600_000;
export const IDLE_LOCK_MS = 5 * 60_000;

/** Durée de verrouillage après `failedAttempts` échecs : 30 s au 5e, doublée ensuite, plafond 1 h. */
export function lockDurationMs(failedAttempts: number): number {
  if (failedAttempts < FAILS_BEFORE_LOCK) return 0;
  return Math.min(MAX_LOCK_MS, BASE_LOCK_MS * 2 ** (failedAttempts - FAILS_BEFORE_LOCK));
}

export type UnlockAvailability =
  | { ok: true }
  | { ok: false; reason: "locked"; until: number }
  | { ok: false; reason: "too_many_failures" }
  | { ok: false; reason: "offline_expired" };

type LockFields = Pick<AgentSession, "failedAttempts" | "lockedUntil" | "lastOnlineCheckAt">;

export function unlockAvailability(s: LockFields, now: number): UnlockAvailability {
  if (s.failedAttempts >= FAILS_BEFORE_RELOGIN) return { ok: false, reason: "too_many_failures" };
  if (now - s.lastOnlineCheckAt > OFFLINE_UNLOCK_MAX_AGE_MS) return { ok: false, reason: "offline_expired" };
  if (s.lockedUntil && now < s.lockedUntil) return { ok: false, reason: "locked", until: s.lockedUntil };
  return { ok: true };
}

export function afterFailure(s: Pick<AgentSession, "failedAttempts">, now: number): Pick<AgentSession, "failedAttempts" | "lockedUntil"> {
  const failedAttempts = s.failedAttempts + 1;
  const d = lockDurationMs(failedAttempts);
  return { failedAttempts, lockedUntil: d > 0 ? now + d : null };
}

export function afterSuccess(): Pick<AgentSession, "failedAttempts" | "lockedUntil"> {
  return { failedAttempts: 0, lockedUntil: null };
}

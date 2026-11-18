import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { db, updateCurrentSession } from "../db/db";
import type { AgentSession } from "../db/types";
import { lockDurationMs, OFFLINE_UNLOCK_MAX_AGE_MS, unlockAvailability } from "./lockPolicy";
import { getCurrentSession, loginOnline, unlockOffline } from "./session";
import { createVerifier, MIN_ITERATIONS } from "./verifier";
import { getTokens, refreshTokens } from "./tokens";

const PASSWORD = "laabal2026";
const ITER = 1_000; // tests rapides ; en production : calibré, >= 100 000

async function seedSession(over: Partial<AgentSession> = {}): Promise<AgentSession> {
  const v = await createVerifier(PASSWORD, ITER);
  const s: AgentSession = {
    key: "current",
    agentId: "agent-a",
    displayName: "Agent A",
    username: "agent1",
    role: "agent",
    deviceId: "dev-1",
    accessToken: "acc",
    accessExpiresAt: Date.now() + 900_000,
    refreshToken: "ref",
    refreshExpiresAt: Date.now() + 30 * 86400_000,
    ...v,
    failedAttempts: 0,
    lockedUntil: null,
    lastOnlineCheckAt: Date.now(),
    ...over,
  };
  await db.session.put(s);
  return s;
}

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(async () => {
  await db.delete();
  await db.open();
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("politique de verrouillage", () => {
  it("30 s au 5e échec, doublé ensuite, plafonné à 1 h", () => {
    expect(lockDurationMs(4)).toBe(0);
    expect(lockDurationMs(5)).toBe(30_000);
    expect(lockDurationMs(6)).toBe(60_000);
    expect(lockDurationMs(9)).toBe(480_000);
    expect(lockDurationMs(20)).toBe(3_600_000);
  });

  it("expire 14 jours après la dernière vérification en ligne", () => {
    const now = Date.now();
    const base = { failedAttempts: 0, lockedUntil: null };
    expect(unlockAvailability({ ...base, lastOnlineCheckAt: now - OFFLINE_UNLOCK_MAX_AGE_MS + 60_000 }, now).ok).toBe(true);
    const r = unlockAvailability({ ...base, lastOnlineCheckAt: now - OFFLINE_UNLOCK_MAX_AGE_MS - 1 }, now);
    expect(r).toEqual({ ok: false, reason: "offline_expired" });
  });
});

describe("déverrouillage hors ligne", () => {
  it("réussit avec le bon mot de passe sans aucun appel réseau", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    await seedSession({ failedAttempts: 3 });
    const r = await unlockOffline(PASSWORD);
    expect(r.ok).toBe(true);
    expect((await getCurrentSession())?.failedAttempts).toBe(0);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("verrouille après 5 échecs, même avec le bon mot de passe ensuite", async () => {
    await seedSession();
    let now = 1_000_000_000_000;
    await updateCurrentSession({ lastOnlineCheckAt: now });
    for (let i = 1; i <= 4; i++) {
      const r = await unlockOffline("faux", () => now);
      expect(r).toMatchObject({ ok: false, reason: "wrong_password", failedAttempts: i, lockedUntil: null });
    }
    const fifth = await unlockOffline("faux", () => now);
    expect(fifth).toMatchObject({ ok: false, reason: "wrong_password", failedAttempts: 5, lockedUntil: now + 30_000 });

    // Écran verrouillé : le bon mot de passe est refusé sans même être vérifié
    const locked = await unlockOffline(PASSWORD, () => now + 10_000);
    expect(locked).toEqual({ ok: false, reason: "locked", until: now + 30_000 });

    // Après le délai, un nouvel échec double la durée
    now += 31_000;
    const sixth = await unlockOffline("faux", () => now);
    expect(sixth).toMatchObject({ failedAttempts: 6, lockedUntil: now + 60_000 });

    // Après le délai, le bon mot de passe passe et remet le compteur à zéro
    now += 61_000;
    const ok = await unlockOffline(PASSWORD, () => now);
    expect(ok.ok).toBe(true);
    expect((await getCurrentSession())?.failedAttempts).toBe(0);
  });

  it("exige une reconnexion en ligne après 10 échecs", async () => {
    await seedSession({ failedAttempts: 9, lockedUntil: null });
    const r = await unlockOffline("faux");
    expect(r).toEqual({ ok: false, reason: "too_many_failures" });
    expect(await unlockOffline(PASSWORD)).toEqual({ ok: false, reason: "too_many_failures" });
  });

  it("refuse après 14 jours sans vérification en ligne", async () => {
    await seedSession({ lastOnlineCheckAt: Date.now() - OFFLINE_UNLOCK_MAX_AGE_MS - 1000 });
    expect(await unlockOffline(PASSWORD)).toEqual({ ok: false, reason: "offline_expired" });
  });
});

describe("connexion en ligne", () => {
  const server = {
    agentId: "agent-b",
    username: "agent2",
    displayName: "Agent B",
    role: "agent",
    accessToken: "acc-b",
    accessExpiresAt: Date.now() + 900_000,
    refreshToken: "ref-b",
    refreshExpiresAt: Date.now() + 30 * 86400_000,
    serverTime: Date.now(),
  };

  it("stocke un vérificateur PBKDF2 et jamais le mot de passe", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(200, server)));
    const s = await loginOnline("agent2", PASSWORD, { iterations: ITER });
    expect(s.pwIterations).toBe(ITER);
    expect(JSON.stringify(await db.session.toArray())).not.toContain(PASSWORD);
    expect(MIN_ITERATIONS).toBe(100_000);
  });

  it("un second agent ne supprime pas les jetons ni les rapports du premier", async () => {
    await seedSession();
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(200, server)));
    await loginOnline("agent2", PASSWORD, { iterations: ITER });
    expect((await getCurrentSession())?.agentId).toBe("agent-b");
    expect((await getTokens("agent-a"))?.refreshToken).toBe("ref");
    expect((await getTokens("agent-b"))?.refreshToken).toBe("ref-b");
  });

  it("refresh 401 : session effacée, reconnexion exigée", async () => {
    await seedSession({ accessExpiresAt: 0 });
    vi.stubGlobal("fetch", vi.fn(async () => jsonResponse(401, { detail: "agent_desactive" })));
    await expect(refreshTokens("agent-a")).rejects.toThrow(/désactivé/);
    expect(await getCurrentSession()).toBeUndefined();
    expect((await db.meta.get("sessionEnded"))?.value).toMatchObject({ reason: "agent_desactive", username: "agent1" });
  });

  it("calibre au moins 100 000 itérations", async () => {
    const { calibrateIterations } = await import("./verifier");
    expect(await calibrateIterations(5)).toBeGreaterThanOrEqual(100_000);
  });
});

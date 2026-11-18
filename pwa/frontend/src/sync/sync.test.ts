import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { db } from "../db/db";
import { resetInterruptedSyncs, saveReport } from "../db/reports";
import type { AgentSession, AgentTokens } from "../db/types";
import { makeReport, makeReportWithPhoto } from "../test/factories";
import { backoffMs, runSync, retryNow } from "./engine";
import { refreshServerStatuses } from "./status";

type Handler = (req: { url: string; method: string; headers: Record<string, string>; body: unknown }) => Response | Promise<Response>;

const json = (status: number, body: unknown = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

/** Remplace fetch par un mini-serveur ; renvoie la liste des requêtes reçues. */
function mockServer(handler: Handler) {
  const calls: { url: string; method: string; headers: Record<string, string>; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const req = {
        url,
        method: init.method ?? "GET",
        headers: (init.headers ?? {}) as Record<string, string>,
        body: typeof init.body === "string" ? JSON.parse(init.body) : init.body,
      };
      calls.push(req);
      await new Promise((r) => setTimeout(r, 5)); // latence réseau
      return handler(req);
    }),
  );
  return calls;
}

const posts = <T extends { url: string; method: string }>(calls: T[]): T[] =>
  calls.filter((c) => c.method === "POST" && c.url === "/api/reports");

async function seedAgent(agentId = "agent-a", over: Partial<AgentSession> = {}) {
  await db.meta.put({ key: "deviceId", value: "11111111-1111-4111-8111-111111111111" });
  await db.session.put({
    key: "current",
    agentId,
    displayName: "Agent A",
    username: "agent1",
    role: "agent",
    deviceId: "11111111-1111-4111-8111-111111111111",
    accessToken: `acc-${agentId}`,
    accessExpiresAt: Date.now() + 900_000,
    refreshToken: `ref-${agentId}`,
    refreshExpiresAt: Date.now() + 30 * 86400_000,
    pwSalt: "",
    pwHash: "",
    pwIterations: 1,
    failedAttempts: 0,
    lockedUntil: null,
    lastOnlineCheckAt: Date.now(),
    ...over,
  } satisfies AgentSession);
}

beforeEach(async () => {
  await db.delete();
  await db.open();
  await seedAgent();
});
afterEach(() => vi.unstubAllGlobals());

describe("synchro", () => {
  it("2xx : rapport synchronisé, payload propre, Idempotency-Key = id", async () => {
    const r = makeReport();
    await saveReport(r);
    const calls = mockServer(() => json(201, { status: "recu", flags: [] }));
    const s = await runSync();
    expect(s.synced).toBe(1);
    const stored = await db.reports.get(r.id);
    expect(stored).toMatchObject({ syncState: "synced", reportSent: true, serverStatus: "recu" });
    expect(stored?.syncedAt).toBeGreaterThan(0);
    const p = posts(calls)[0];
    expect(p.headers["Idempotency-Key"]).toBe(r.id);
    expect(p.headers.Authorization).toBe("Bearer acc-agent-a");
    expect(p.body).not.toHaveProperty("syncState");
    expect(p.body).toMatchObject({ id: r.id, agentId: "agent-a", accuracyM: 8 });
    expect(await db.syncLog.where("reportId").equals(r.id).count()).toBe(1);
  });

  it("5xx : état error avec backoff exponentiel, puis succès", async () => {
    const r = makeReport();
    await saveReport(r);
    mockServer(() => json(503, { detail: "maintenance" }));
    const t0 = Date.now();
    await runSync();
    let st = await db.reports.get(r.id);
    expect(st).toMatchObject({ syncState: "error", attempts: 1 });
    expect(st!.nextRetryAt! - t0).toBeGreaterThanOrEqual(5_000 - 50);
    expect(st!.nextRetryAt! - t0).toBeLessThan(6_000);
    expect(st!.lastError).toContain("503");

    // Pas encore l'heure : aucun envoi
    const calls = mockServer(() => json(503));
    await runSync();
    expect(calls).toHaveLength(0);

    // Échéance passée : 2e échec, délai doublé
    await db.reports.update(r.id, { nextRetryAt: 0 });
    await runSync();
    st = await db.reports.get(r.id);
    expect(st).toMatchObject({ syncState: "error", attempts: 2 });
    expect(st!.nextRetryAt! - Date.now()).toBeGreaterThan(9_000);

    expect(backoffMs(1)).toBe(5_000);
    expect(backoffMs(2)).toBe(10_000);
    expect(backoffMs(20)).toBe(15 * 60_000);

    await retryNow(r.id);
    mockServer(() => json(201, { status: "recu" }));
    await runSync();
    expect((await db.reports.get(r.id))?.syncState).toBe("synced");
  });

  it("4xx : état to_fix avec le message, pas de nouvel essai", async () => {
    const r = makeReport();
    await saveReport(r);
    mockServer(() => json(422, { detail: "Données invalides – lat : Input should be less than or equal to 90" }));
    await runSync();
    const st = await db.reports.get(r.id);
    expect(st?.syncState).toBe("to_fix");
    expect(st?.lastError).toContain("lat");
    const calls = mockServer(() => json(201));
    await runSync({ force: true });
    expect(calls).toHaveLength(0);
  });

  it("403 (id d'un autre agent) : to_fix", async () => {
    await saveReport(makeReport());
    mockServer(() => json(403, { detail: "cet id de rapport appartient à un autre agent" }));
    await runSync();
    expect((await db.reports.toArray())[0].syncState).toBe("to_fix");
  });

  it("409 (déjà reçu) : considéré comme un succès", async () => {
    const r = makeReport();
    await saveReport(r);
    mockServer(() => json(409, { detail: "deja_recu" }));
    await runSync();
    expect((await db.reports.get(r.id))).toMatchObject({ syncState: "synced", reportSent: true });
  });

  it("erreur réseau : error avec backoff, les suivants ne sont pas tentés", async () => {
    await saveReport(makeReport({ createdAt: 1 }));
    await saveReport(makeReport({ createdAt: 2 }));
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    const s = await runSync();
    expect(s.offline).toBe(true);
    const states = (await db.reports.orderBy("createdAt").toArray()).map((r) => [r.syncState, r.attempts]);
    expect(states).toEqual([
      ["error", 1],
      ["pending", 0],
    ]);
  });

  it("reprise après un `syncing` interrompu : renvoi idempotent, une seule requête", async () => {
    const r = makeReport({ syncState: "syncing" });
    await saveReport(r);
    const calls = mockServer(() => json(200, { status: "recu", duplicate: true }));
    await runSync();
    expect(calls).toHaveLength(0); // `syncing` n'est pas repris tant que l'app n'a pas redémarré
    await resetInterruptedSyncs(); // démarrage de l'app
    await runSync();
    expect(posts(calls)).toHaveLength(1);
    expect((await db.reports.get(r.id))?.syncState).toBe("synced");
  });

  it("pas de double envoi concurrent", async () => {
    for (let i = 0; i < 3; i++) await saveReport(makeReport({ createdAt: i }));
    const calls = mockServer(() => json(201, { status: "recu" }));
    const results = await Promise.all([runSync(), runSync(), runSync()]);
    expect(results.filter((x) => x.skipped)).toHaveLength(2);
    expect(posts(calls)).toHaveLength(3);
    expect(new Set(posts(calls).map((c) => (c.body as { id: string }).id)).size).toBe(3);
    expect(await db.reports.where("syncState").equals("synced").count()).toBe(3);
  });

  it("un rapport ajouté pendant une synchro est envoyé dans la foulée", async () => {
    await saveReport(makeReport({ createdAt: 1 }));
    const calls = mockServer(() => json(201, { status: "recu" }));
    const first = runSync();
    await saveReport(makeReport({ createdAt: 2 }));
    const second = await runSync(); // verrou pris -> relance demandée
    expect(second.skipped).toBe(true);
    await first;
    expect(posts(calls)).toHaveLength(2);
  });

  it("401 : refresh du jeton puis un seul nouvel essai", async () => {
    await saveReport(makeReport());
    let n = 0;
    const calls = mockServer((req) => {
      if (req.url === "/api/auth/refresh") {
        return json(200, {
          agentId: "agent-a",
          username: "agent1",
          displayName: "Agent A",
          role: "agent",
          accessToken: "acc-neuf",
          accessExpiresAt: Date.now() + 900_000,
          refreshToken: "ref-neuf",
          refreshExpiresAt: Date.now() + 30 * 86400_000,
          serverTime: Date.now(),
        });
      }
      n += 1;
      return n === 1 ? json(401, { detail: "jeton_expire" }) : json(201, { status: "recu" });
    });
    await runSync();
    expect(calls.map((c) => c.url)).toEqual(["/api/reports", "/api/auth/refresh", "/api/reports"]);
    expect(calls[2].headers.Authorization).toBe("Bearer acc-neuf");
    expect((await db.reports.toArray())[0].syncState).toBe("synced");
    expect(((await db.session.get("current")) as AgentSession).refreshToken).toBe("ref-neuf");
  });

  it("refresh 401 : session effacée, rapports conservés en attente", async () => {
    await saveReport(makeReport());
    mockServer((req) => (req.url === "/api/auth/refresh" ? json(401, { detail: "refresh_revoque" }) : json(401, { detail: "jeton_expire" })));
    const s = await runSync();
    expect(s.waitingAuth).toBe(1);
    expect(await db.session.get("current")).toBeUndefined();
    const r = (await db.reports.toArray())[0];
    expect(r.syncState).toBe("pending");
    expect(r.attempts).toBe(0);
    // Sans jeton, plus aucune requête
    const calls = mockServer(() => json(201));
    await runSync();
    expect(calls).toHaveLength(0);
  });

  it("chaque rapport part avec le jeton de SON agent ; sans jeton il reste en attente", async () => {
    await db.session.put({
      key: "agent:agent-b",
      agentId: "agent-b",
      displayName: "Agent B",
      accessToken: "acc-agent-b",
      accessExpiresAt: Date.now() + 900_000,
      refreshToken: "ref-b",
      refreshExpiresAt: Date.now() + 86400_000,
    } satisfies AgentTokens);
    await saveReport(makeReport({ agentId: "agent-a", createdAt: 1 }));
    await saveReport(makeReport({ agentId: "agent-b", createdAt: 2 }));
    const orphan = makeReport({ agentId: "agent-c", createdAt: 3 });
    await saveReport(orphan);
    const calls = mockServer(() => json(201, { status: "recu" }));
    const s = await runSync();
    expect(posts(calls).map((c) => c.headers.Authorization)).toEqual(["Bearer acc-agent-a", "Bearer acc-agent-b"]);
    expect(s.waitingAuth).toBe(1);
    expect((await db.reports.get(orphan.id))?.syncState).toBe("pending");
  });

  it("photo : PUT après le rapport, empreinte en en-tête, blob local supprimé", async () => {
    const { report, photo } = makeReportWithPhoto();
    await saveReport(report, photo);
    const calls = mockServer(() => json(200, { status: "recu" }));
    await runSync();
    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.url).toBe(`/api/reports/${report.id}/photo`);
    expect(put.headers["Content-Type"]).toBe("image/jpeg");
    expect(put.headers["X-Photo-Sha256"]).toBe(photo.sha256);
    expect(put.body).toBeInstanceOf(Blob);
    const st = await db.reports.get(report.id);
    expect(st).toMatchObject({ syncState: "synced", reportSent: true, photoSent: true, photoSha256: photo.sha256 });
    expect(await db.photos.count()).toBe(0);
  });

  it("photo en échec 5xx : le rapport n'est pas renvoyé au prochain essai", async () => {
    const { report, photo } = makeReportWithPhoto();
    await saveReport(report, photo);
    mockServer((req) => (req.method === "PUT" ? json(500) : json(201, { status: "recu" })));
    await runSync();
    expect(await db.reports.get(report.id)).toMatchObject({ syncState: "error", reportSent: true, photoSent: false });
    await retryNow(report.id);
    const calls = mockServer(() => json(200));
    await runSync();
    expect(calls.map((c) => c.method)).toEqual(["PUT"]);
    expect((await db.reports.get(report.id))?.syncState).toBe("synced");
  });

  it("rafraîchit le statut Laabal des rapports synchronisés", async () => {
    const r = makeReport({ syncState: "synced", reportSent: true, syncedAt: Date.now(), serverStatus: "recu" });
    await saveReport(r);
    const calls = mockServer(() => json(200, { reports: [{ id: r.id, status: "confirme", flags: [] }] }));
    expect(await refreshServerStatuses()).toBe(1);
    expect(calls[0].url).toBe(`/api/reports/status?ids=${r.id}`);
    expect((await db.reports.get(r.id))?.serverStatus).toBe("confirme");
  });
});

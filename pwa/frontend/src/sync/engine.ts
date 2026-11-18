/**
 * Synchronisation idempotente en deux étapes (rapport puis photo).
 * Code sans DOM : utilisable depuis la page ET le service worker (Background Sync).
 */
import { readError, NetworkError } from "../api/client";
import { agentsWithTokens, authedFetch, AuthRequiredError, ServerError } from "../auth/tokens";
import { db } from "../db/db";
import type { Report, ServerStatus, SyncLogEntry } from "../db/types";
import { tryWithLock } from "../lib/mutex";

export const SYNC_LOCK = "laabal-sync";
export const BG_SYNC_TAG = "laabal-sync";
const BASE_BACKOFF_MS = 5_000;
const MAX_BACKOFF_MS = 15 * 60_000;
const SYNC_LOG_MAX = 500;

/** 5 s × 2^n (n = nombre d'échecs précédents), plafond 15 min. */
export function backoffMs(attempts: number): number {
  return Math.min(MAX_BACKOFF_MS, BASE_BACKOFF_MS * 2 ** Math.max(0, attempts - 1));
}

export function isRetryableStatus(status: number): boolean {
  return status >= 500 || status === 408 || status === 429;
}

export interface SyncSummary {
  skipped: boolean;
  synced: number;
  errors: number;
  toFix: number;
  waitingAuth: number;
  offline: boolean;
}

const empty = (): SyncSummary => ({ skipped: false, synced: 0, errors: 0, toFix: 0, waitingAuth: 0, offline: false });

// --- petit état observable (pour l'interface) ---------------------------------------------
export interface SyncActivity {
  running: boolean;
  lastAt: number | null;
  last: SyncSummary | null;
}
let activity: SyncActivity = { running: false, lastAt: null, last: null };
const listeners = new Set<() => void>();
export function getSyncActivity(): SyncActivity {
  return activity;
}
export function subscribeSyncActivity(cb: () => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}
function setActivity(patch: Partial<SyncActivity>) {
  activity = { ...activity, ...patch };
  listeners.forEach((l) => l());
}

/** Corps envoyé au serveur : uniquement les champs métier (le serveur refuse les champs inconnus). */
export function toServerPayload(r: Report): Record<string, unknown> {
  return {
    id: r.id,
    schemaVersion: r.schemaVersion,
    agentId: r.agentId,
    agentName: r.agentName,
    deviceId: r.deviceId,
    createdAt: r.createdAt,
    category: r.category,
    volumeEstimate: r.volumeEstimate,
    ...(r.note ? { note: r.note } : {}),
    lat: r.lat,
    lon: r.lon,
    accuracyM: r.accuracyM,
    positionTimestamp: r.positionTimestamp,
    positionSource: r.positionSource,
    positionStatus: r.positionStatus,
    photoSha256: r.photoSha256,
  };
}

async function log(entry: Omit<SyncLogEntry, "id" | "at">): Promise<void> {
  await db.syncLog.add({ ...entry, at: Date.now() });
}

async function pruneLog(): Promise<void> {
  const n = await db.syncLog.count();
  if (n > SYNC_LOG_MAX) {
    const keys = await db.syncLog.orderBy("id").limit(n - SYNC_LOG_MAX).primaryKeys();
    await db.syncLog.bulkDelete(keys);
  }
}

/** Passe un rapport à `syncing` seulement s'il est encore éligible (protège contre un double envoi). */
async function claim(id: string, force: boolean, now: number): Promise<Report | null> {
  return db.transaction("rw", db.reports, async () => {
    const r = await db.reports.get(id);
    if (!r || (r.syncState !== "pending" && r.syncState !== "error")) return null;
    if (!force && r.nextRetryAt && r.nextRetryAt > now) return null;
    await db.reports.update(id, { syncState: "syncing" });
    return { ...r, syncState: "syncing" };
  });
}

async function markError(r: Report, message: string): Promise<void> {
  const attempts = (r.attempts ?? 0) + 1;
  await db.reports.update(r.id, {
    syncState: "error",
    attempts,
    lastError: message,
    nextRetryAt: Date.now() + backoffMs(attempts),
  });
}

async function markToFix(r: Report, message: string): Promise<void> {
  await db.reports.update(r.id, {
    syncState: "to_fix",
    attempts: (r.attempts ?? 0) + 1,
    lastError: message,
    nextRetryAt: undefined,
  });
}

type Outcome = "synced" | "error" | "to_fix" | "auth" | "network";

interface ReportResponse {
  status?: ServerStatus;
  flags?: string[];
}

async function processReport(r: Report): Promise<Outcome> {
  try {
    // Étape 1 : le rapport (idempotent grâce à l'id client)
    if (!r.reportSent) {
      const res = await authedFetch(r.agentId, "/api/reports", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": r.id },
        body: JSON.stringify(toServerPayload(r)),
      });
      if (res.ok || res.status === 409) {
        const body = (await res.json().catch(() => ({}))) as ReportResponse;
        await db.reports.update(r.id, { reportSent: true, serverStatus: body.status ?? "recu", serverFlags: body.flags ?? [] });
        r = { ...r, reportSent: true };
        await log({ reportId: r.id, step: "report", ok: true, httpStatus: res.status });
      } else {
        const msg = await readError(res);
        await log({ reportId: r.id, step: "report", ok: false, httpStatus: res.status, message: msg });
        if (isRetryableStatus(res.status)) {
          await markError(r, msg);
          return "error";
        }
        await markToFix(r, msg);
        return "to_fix";
      }
    }

    // Étape 2 : la photo floutée (idempotente : même empreinte = succès sans réécriture)
    if (r.photoId && !r.photoSent) {
      const photo = await db.photos.get(r.photoId);
      if (photo?.blob) {
        const res = await authedFetch(
          r.agentId,
          `/api/reports/${r.id}/photo`,
          { method: "PUT", headers: { "Content-Type": "image/jpeg", "X-Photo-Sha256": photo.sha256 }, body: photo.blob },
          60_000,
        );
        if (res.ok) {
          await db.reports.update(r.id, { photoSent: true });
          await log({ reportId: r.id, step: "photo", ok: true, httpStatus: res.status });
        } else {
          const msg = await readError(res);
          await log({ reportId: r.id, step: "photo", ok: false, httpStatus: res.status, message: msg });
          if (res.status === 404) {
            // Le serveur ne connaît pas (plus) le rapport : on le renverra au prochain essai.
            await db.reports.update(r.id, { reportSent: false });
            await markError(r, "Rapport inconnu du serveur : renvoi prévu");
            return "error";
          }
          if (isRetryableStatus(res.status)) {
            await markError(r, `Photo : ${msg}`);
            return "error";
          }
          await markToFix(r, `Photo refusée : ${msg}`);
          return "to_fix";
        }
      }
    }

    // Succès complet : on supprime le blob local, on garde l'empreinte dans le rapport.
    await db.transaction("rw", db.reports, db.photos, async () => {
      await db.reports.update(r.id, {
        syncState: "synced",
        syncedAt: Date.now(),
        photoSent: !!r.photoId,
        lastError: undefined,
        nextRetryAt: undefined,
      });
      if (r.photoId) await db.photos.delete(r.photoId);
    });
    return "synced";
  } catch (e) {
    if (e instanceof AuthRequiredError) {
      // Pas un échec du rapport : il attend la reconnexion de SON agent.
      await db.reports.update(r.id, { syncState: "pending", lastError: e.message });
      await log({ reportId: r.id, step: "auth", ok: false, message: e.message });
      return "auth";
    }
    const msg = e instanceof NetworkError ? e.message : e instanceof ServerError ? e.message : `Erreur : ${(e as Error).message}`;
    await markError(r, msg);
    await log({ reportId: r.id, step: "report", ok: false, message: msg });
    return e instanceof NetworkError ? "network" : "error";
  }
}

async function syncOnce(force: boolean): Promise<SyncSummary> {
  const summary = empty();
  const now = Date.now();
  const candidates = await db.reports.where("syncState").anyOf("pending", "error").toArray();
  const due = candidates
    .filter((r) => force || !r.nextRetryAt || r.nextRetryAt <= now)
    .sort((a, b) => a.createdAt - b.createdAt);
  if (due.length === 0) return summary;
  const withTokens = await agentsWithTokens();

  for (const candidate of due) {
    if (!withTokens.has(candidate.agentId)) {
      summary.waitingAuth += 1; // jeton de cet agent absent : le rapport reste en attente
      continue;
    }
    const r = await claim(candidate.id, force, now);
    if (!r) continue;
    const outcome = await processReport(r);
    if (outcome === "synced") summary.synced += 1;
    else if (outcome === "to_fix") summary.toFix += 1;
    else if (outcome === "auth") {
      summary.waitingAuth += 1;
      withTokens.delete(r.agentId);
    } else summary.errors += 1;
    if (outcome === "network") {
      summary.offline = true;
      break; // inutile d'essayer les suivants : ils restent en attente sans compter d'échec
    }
  }
  return summary;
}

let rerunRequested = false;

/** Lance une synchro. Un verrou empêche deux synchros simultanées (onglets et service worker compris). */
export async function runSync(opts: { force?: boolean } = {}): Promise<SyncSummary> {
  const nav = (globalThis as { navigator?: { onLine?: boolean } }).navigator;
  if (nav?.onLine === false) return { ...empty(), offline: true };

  const res = await tryWithLock(SYNC_LOCK, async () => {
    setActivity({ running: true });
    const total = empty();
    try {
      let force = !!opts.force;
      do {
        rerunRequested = false;
        const s = await syncOnce(force);
        force = false;
        total.synced += s.synced;
        total.errors += s.errors;
        total.toFix += s.toFix;
        total.waitingAuth = s.waitingAuth;
        total.offline = total.offline || s.offline;
        if (s.offline) break;
      } while (rerunRequested);
      await pruneLog();
      return total;
    } finally {
      setActivity({ running: false, lastAt: Date.now(), last: total });
    }
  });
  if (!res.ran) {
    rerunRequested = true; // une synchro tourne déjà : elle refera un passage à la fin
    return { ...empty(), skipped: true };
  }
  return res.value;
}

/** « Réessayer » sur un rapport en erreur : éligible immédiatement. */
export async function retryNow(id: string): Promise<void> {
  await db.reports.where("id").equals(id).and((r) => r.syncState === "error").modify({ nextRetryAt: 0 });
}

/** Prochaine échéance de nouvel essai (pour programmer un minuteur), ou null. */
export async function nextRetryAt(): Promise<number | null> {
  const errs = await db.reports.where("syncState").equals("error").toArray();
  const times = errs.map((r) => r.nextRetryAt ?? 0);
  return times.length ? Math.min(...times) : null;
}

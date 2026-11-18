/**
 * Déclencheurs de synchro côté page : ouverture, retour du réseau, retour au premier plan,
 * juste après un enregistrement, minuteur de nouvel essai, bouton « Envoyer maintenant ».
 * Background Sync est un bonus (Chrome Android) : on n'en dépend pas.
 */
import { nextRetryAt, runSync, type SyncSummary } from "./engine";
import { refreshServerStatuses } from "./status";

export const BG_SYNC_TAG = "laabal-sync";
const SAFETY_INTERVAL_MS = 60_000;
const STATUS_REFRESH_MS = 5 * 60_000;

let retryTimer: ReturnType<typeof setTimeout> | null = null;
let lastStatusRefresh = 0;

async function scheduleRetry(): Promise<void> {
  if (retryTimer) clearTimeout(retryTimer);
  retryTimer = null;
  const at = await nextRetryAt();
  if (at == null) return;
  const delay = Math.max(1_000, at - Date.now());
  retryTimer = setTimeout(() => void kick(), Math.min(delay, 2 ** 31 - 1));
}

async function maybeRefreshStatuses(force = false): Promise<void> {
  if (!force && Date.now() - lastStatusRefresh < STATUS_REFRESH_MS) return;
  lastStatusRefresh = Date.now();
  await refreshServerStatuses().catch(() => 0);
}

async function kick(force = false): Promise<SyncSummary> {
  const s = await runSync({ force });
  await scheduleRetry();
  if (!s.offline && !s.skipped) {
    await maybeRefreshStatuses(s.synced > 0);
  }
  return s;
}

/** Bouton « Envoyer maintenant » : ignore les délais d'attente des rapports en erreur. */
export function syncNow(): Promise<SyncSummary> {
  return kick(true);
}

/** Juste après `saveReport`. */
export function syncAfterSave(): void {
  void kick();
  void registerBackgroundSync();
}

async function registerBackgroundSync(): Promise<void> {
  try {
    if (!("serviceWorker" in navigator)) return;
    const reg = (await navigator.serviceWorker.ready) as ServiceWorkerRegistration & {
      sync?: { register: (tag: string) => Promise<void> };
    };
    await reg.sync?.register(BG_SYNC_TAG);
  } catch {
    /* non supporté ou refusé : les autres déclencheurs suffisent */
  }
}

export function startSyncTriggers(): () => void {
  const onOnline = () => void kick();
  const onVisible = () => {
    if (document.visibilityState === "visible") void kick();
  };
  window.addEventListener("online", onOnline);
  document.addEventListener("visibilitychange", onVisible);
  const id = setInterval(() => {
    if (navigator.onLine && document.visibilityState === "visible") void kick();
  }, SAFETY_INTERVAL_MS);
  void kick().then(() => maybeRefreshStatuses(true)); // ouverture de l'app
  return () => {
    window.removeEventListener("online", onOnline);
    document.removeEventListener("visibilitychange", onVisible);
    clearInterval(id);
    if (retryTimer) clearTimeout(retryTimer);
  };
}

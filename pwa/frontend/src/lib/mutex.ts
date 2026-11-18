/**
 * Verrou exclusif nommé : Web Locks API (partagé entre onglets et service worker) si disponible,
 * sinon verrou en mémoire (tests, vieux navigateurs).
 */
const memoryLocks = new Map<string, Promise<unknown>>();

type LockManagerLike = {
  request: <T>(name: string, opts: { ifAvailable?: boolean }, cb: (lock: unknown) => Promise<T>) => Promise<T>;
};

function lockManager(): LockManagerLike | null {
  const nav = (globalThis as { navigator?: { locks?: LockManagerLike } }).navigator;
  return nav?.locks && typeof nav.locks.request === "function" ? nav.locks : null;
}

/** Exécute `fn` si le verrou est libre ; sinon renvoie `busy` sans attendre. */
export async function tryWithLock<T>(name: string, fn: () => Promise<T>): Promise<{ ran: true; value: T } | { ran: false }> {
  const lm = lockManager();
  if (lm) {
    return lm.request(name, { ifAvailable: true }, async (lock) => {
      if (!lock) return { ran: false } as const;
      return { ran: true, value: await fn() } as const;
    });
  }
  if (memoryLocks.has(name)) return { ran: false };
  const p = fn();
  memoryLocks.set(name, p);
  try {
    return { ran: true, value: await p };
  } finally {
    memoryLocks.delete(name);
  }
}

/** Exécute `fn` dès que le verrou est libre (attente). */
export async function withLock<T>(name: string, fn: () => Promise<T>): Promise<T> {
  const lm = lockManager();
  if (lm) return lm.request(name, {}, () => fn());
  while (memoryLocks.has(name)) {
    try {
      await memoryLocks.get(name);
    } catch {
      /* l'erreur appartient à l'autre appelant */
    }
  }
  const p = fn();
  memoryLocks.set(name, p);
  try {
    return await p;
  } finally {
    memoryLocks.delete(name);
  }
}

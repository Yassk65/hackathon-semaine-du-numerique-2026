import { db, DB_SCHEMA_VERSION } from "./db";
import { uuidv4 } from "../lib/uuid";

async function getMeta<T>(key: string): Promise<T | undefined> {
  const row = await db.meta.get(key);
  return row?.value as T | undefined;
}

async function setMeta(key: string, value: unknown): Promise<void> {
  await db.meta.put({ key, value });
}

/** UUID de l'appareil, généré une seule fois et conservé dans `meta`. */
export async function getDeviceId(): Promise<string> {
  return db.transaction("rw", db.meta, async () => {
    const existing = await getMeta<string>("deviceId");
    if (existing) return existing;
    const id = uuidv4();
    await setMeta("deviceId", id);
    return id;
  });
}

/** Demande un stockage persistant au premier lancement (évite l'éviction d'IndexedDB). */
export async function requestPersistenceOnce(): Promise<boolean | null> {
  const asked = await getMeta<boolean>("persistRequested");
  if (asked) return (await navigator.storage?.persisted?.()) ?? null;
  await setMeta("persistRequested", true);
  await setMeta("schemaVersion", DB_SCHEMA_VERSION);
  if (!navigator.storage?.persist) return null;
  try {
    return await navigator.storage.persist();
  } catch {
    return null;
  }
}

export { getMeta, setMeta };

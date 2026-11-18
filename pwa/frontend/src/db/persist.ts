import { DB_SCHEMA_VERSION } from "./db";
import { getMeta, setMeta } from "./meta";

/** Demande un stockage persistant au premier lancement (évite l'éviction d'IndexedDB). Page uniquement. */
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

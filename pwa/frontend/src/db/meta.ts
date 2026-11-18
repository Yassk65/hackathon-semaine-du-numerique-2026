import { db } from "./db";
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

export { getMeta, setMeta };

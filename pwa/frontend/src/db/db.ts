import Dexie, { type EntityTable } from "dexie";
import type { MetaRow, Photo, Report, SessionRow, SyncLogEntry } from "./types";

export const DB_NAME = "laabal";
export const DB_SCHEMA_VERSION = 1;

export class LaabalDB extends Dexie {
  session!: EntityTable<SessionRow, "key">;
  reports!: EntityTable<Report, "id">;
  photos!: EntityTable<Photo, "id">;
  syncLog!: EntityTable<SyncLogEntry, "id">;
  meta!: EntityTable<MetaRow, "key">;

  constructor(name = DB_NAME) {
    super(name);
    // Évolutions futures : ajouter this.version(2).stores({...}).upgrade(tx => ...)
    // sans jamais modifier la version 1 (les données locales sont migrées, pas effacées).
    this.version(1).stores({
      session: "key",
      reports: "id, agentId, syncState, createdAt, [agentId+syncState]",
      photos: "id, reportId",
      syncLog: "++id, reportId, at",
      meta: "key",
    });
  }
}

export const db = new LaabalDB();

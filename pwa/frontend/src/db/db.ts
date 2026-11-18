import Dexie, { type EntityTable } from "dexie";
import type { AgentSession, AgentTokens, MetaRow, Photo, Report, SessionRow, SyncLogEntry } from "./types";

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

/**
 * Mise à jour partielle de la session courante. La table `session` contient un type union
 * (session courante / jetons d'un autre agent), que le typage de Dexie réduit aux champs communs.
 */
export function updateCurrentSession(patch: Partial<Omit<AgentSession, "key">>): Promise<number> {
  return db.session.update("current", patch as never);
}

export function updateAgentTokens(key: AgentTokens["key"], patch: Partial<Omit<AgentTokens, "key">>): Promise<number> {
  return db.session.update(key, patch as never);
}

import { db } from "./db";
import type { Photo, Report } from "./types";

/**
 * Enregistre le rapport et sa photo dans UNE SEULE transaction Dexie :
 * soit les deux sont écrits, soit aucun.
 */
export async function saveReport(report: Report, photo?: Photo | null): Promise<void> {
  if (photo) {
    if (photo.reportId !== report.id) throw new Error("photo.reportId ne correspond pas au rapport");
    if (report.photoId !== photo.id) throw new Error("report.photoId ne correspond pas à la photo");
    if (report.photoSha256 !== photo.sha256) throw new Error("empreinte photo incohérente");
  } else if (report.photoId) {
    throw new Error("report.photoId défini sans photo");
  }
  await db.transaction("rw", db.reports, db.photos, async () => {
    await db.reports.add(report);
    if (photo) await db.photos.add(photo);
  });
}

/**
 * Au démarrage : un rapport resté `syncing` signifie que l'app a été fermée pendant l'envoi.
 * On le repasse en `pending` (le serveur est idempotent, le renvoi ne crée pas de doublon).
 */
export async function resetInterruptedSyncs(): Promise<number> {
  return db.reports.where("syncState").equals("syncing").modify({ syncState: "pending" });
}

export async function getReport(id: string): Promise<Report | undefined> {
  return db.reports.get(id);
}

/** Rapports d'un agent, du plus récent au plus ancien. */
export async function listReports(agentId: string): Promise<Report[]> {
  const rows = await db.reports.where("agentId").equals(agentId).toArray();
  return rows.sort((a, b) => b.createdAt - a.createdAt);
}

/** Nombre de rapports pas encore synchronisés (hors « à corriger »). */
export async function countUnsent(agentId?: string): Promise<number> {
  const states = ["pending", "syncing", "error"] as const;
  if (agentId) {
    let n = 0;
    for (const s of states) n += await db.reports.where("[agentId+syncState]").equals([agentId, s]).count();
    return n;
  }
  return db.reports.where("syncState").anyOf(states as unknown as string[]).count();
}

/**
 * Brouillon du signalement en cours, sauvegardé en continu dans IndexedDB (table `meta`).
 * Si Android ferme l'app pendant l'appareil photo ou la galerie, la saisie est restaurée.
 * Seule une photo DÉJÀ floutée et validée peut y figurer (jamais l'original).
 */
import { db } from "../db/db";
import type { BlurStats, Category, VolumeEstimate } from "../db/types";
import type { CapturedPosition } from "./build";

export const DRAFT_KEY = "draft";
export const DRAFT_MAX_AGE_MS = 30 * 60_000;
export const POSITION_MAX_AGE_MS = 10 * 60_000;

export interface DraftPhoto {
  id: string;
  blob: Blob; // JPEG flouté, sans EXIF
  width: number;
  height: number;
  sizeBytes: number;
  sha256: string;
  blur: BlurStats;
}

export interface ReportDraftRecord {
  v: 1;
  agentId: string;
  savedAt: number;
  category: Category | null;
  volume: VolumeEstimate | null;
  note: string;
  correctionRequested: boolean;
  position: CapturedPosition | null;
  photo: DraftPhoto | null;
}

export function isEmptyDraft(d: Pick<ReportDraftRecord, "category" | "volume" | "note" | "photo">): boolean {
  return !d.category && !d.volume && !d.note.trim() && !d.photo;
}

export async function saveDraft(d: Omit<ReportDraftRecord, "v" | "savedAt">, now = Date.now()): Promise<void> {
  if (isEmptyDraft(d)) {
    await clearDraft();
    return;
  }
  await db.meta.put({ key: DRAFT_KEY, value: { ...d, v: 1, savedAt: now } satisfies ReportDraftRecord });
}

/** Brouillon de cet agent s'il a moins de 30 min ; la position n'est gardée que si elle a moins de 10 min. */
export async function loadDraft(agentId: string, now = Date.now()): Promise<ReportDraftRecord | null> {
  const row = (await db.meta.get(DRAFT_KEY))?.value as ReportDraftRecord | undefined;
  if (!row || row.v !== 1) return null;
  if (row.agentId !== agentId || now - row.savedAt > DRAFT_MAX_AGE_MS) {
    await clearDraft();
    return null;
  }
  const pos = row.position && now - row.position.timestamp <= POSITION_MAX_AGE_MS ? row.position : null;
  return { ...row, position: pos };
}

export async function clearDraft(): Promise<void> {
  await db.meta.delete(DRAFT_KEY);
}

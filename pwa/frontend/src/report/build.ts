import type { Category, PositionSource, PositionStatus, Report, VolumeEstimate } from "../db/types";
import { uuidv4 } from "../lib/uuid";

export interface CapturedPosition {
  lat: number;
  lon: number;
  accuracyM: number | null;
  timestamp: number;
  source: Exclude<PositionSource, "none">;
}

export const PRECISE_THRESHOLD_M = 30;

/** ok <= 30 m, imprecise au-delà, a_corriger si aucune position ou correction demandée. */
export function computePositionStatus(pos: CapturedPosition | null, correctionRequested: boolean): PositionStatus {
  if (!pos || correctionRequested) return "a_corriger";
  if (pos.source === "manual") return "ok";
  if (pos.accuracyM == null) return "imprecise";
  return pos.accuracyM <= PRECISE_THRESHOLD_M ? "ok" : "imprecise";
}

export interface ReportDraft {
  category: Category;
  volumeEstimate: VolumeEstimate;
  note: string;
  position: CapturedPosition | null;
  correctionRequested: boolean;
  photo: { id: string; sha256: string } | null;
}

export function buildReport(
  draft: ReportDraft,
  agent: { agentId: string; displayName: string; deviceId: string },
  id: string = uuidv4(),
  now: number = Date.now(),
): Report {
  const pos = draft.position;
  const note = draft.note.trim();
  return {
    id,
    schemaVersion: 1,
    agentId: agent.agentId,
    agentName: agent.displayName,
    deviceId: agent.deviceId,
    createdAt: now,
    category: draft.category,
    volumeEstimate: draft.volumeEstimate,
    ...(note ? { note: note.slice(0, 500) } : {}),
    lat: pos?.lat ?? null,
    lon: pos?.lon ?? null,
    accuracyM: pos?.accuracyM ?? null,
    positionTimestamp: pos?.timestamp ?? null,
    positionSource: pos?.source ?? "none",
    positionStatus: computePositionStatus(pos, draft.correctionRequested),
    photoId: draft.photo?.id ?? null,
    photoSha256: draft.photo?.sha256 ?? null,
    syncState: "pending",
    reportSent: false,
    photoSent: false,
    attempts: 0,
  };
}

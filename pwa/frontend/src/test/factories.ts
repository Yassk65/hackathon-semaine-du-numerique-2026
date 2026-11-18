import type { Photo, Report } from "../db/types";
import { uuidv4 } from "../lib/uuid";

export function makeReport(over: Partial<Report> = {}): Report {
  return {
    id: uuidv4(),
    schemaVersion: 1,
    agentId: "agent-a",
    agentName: "Agent A",
    deviceId: "11111111-1111-4111-8111-111111111111",
    createdAt: Date.now(),
    category: "depotoir_sauvage",
    volumeEstimate: "moyen",
    lat: 12.3714,
    lon: -1.5197,
    accuracyM: 8,
    positionTimestamp: Date.now(),
    positionSource: "gps",
    positionStatus: "ok",
    photoId: null,
    photoSha256: null,
    syncState: "pending",
    reportSent: false,
    photoSent: false,
    attempts: 0,
    ...over,
  };
}

export function makePhoto(reportId: string, over: Partial<Photo> = {}): Photo {
  const bytes = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 0xff, 0xd9]);
  return {
    id: uuidv4(),
    reportId,
    blob: new Blob([bytes], { type: "image/jpeg" }),
    mime: "image/jpeg",
    width: 10,
    height: 10,
    sizeBytes: bytes.length,
    sha256: "a".repeat(64),
    blur: { detector: "none", autoFailed: true, faces: 0, persons: 0, vehicles: 0, manualMasks: 0 },
    createdAt: Date.now(),
    ...over,
  };
}

/** Rapport + photo cohérents. */
export function makeReportWithPhoto(over: Partial<Report> = {}): { report: Report; photo: Photo } {
  const report = makeReport(over);
  const photo = makePhoto(report.id);
  report.photoId = photo.id;
  report.photoSha256 = photo.sha256;
  return { report, photo };
}

import { beforeEach, describe, expect, it } from "vitest";
import { db } from "./db";
import { countUnsent, resetInterruptedSyncs, saveReport } from "./reports";
import { getDeviceId } from "./meta";
import { makePhoto, makeReport, makeReportWithPhoto } from "../test/factories";

beforeEach(async () => {
  await db.delete();
  await db.open();
});

describe("saveReport", () => {
  it("écrit le rapport et sa photo ensemble", async () => {
    const { report, photo } = makeReportWithPhoto();
    await saveReport(report, photo);
    expect(await db.reports.get(report.id)).toBeTruthy();
    const stored = await db.photos.get(photo.id);
    expect(stored?.reportId).toBe(report.id);
  });

  it("est atomique : si la photo échoue, le rapport n'est pas écrit", async () => {
    const { report, photo } = makeReportWithPhoto();
    // Une photo avec le même id existe déjà : l'ajout de la photo échouera dans la transaction.
    await db.photos.add(makePhoto("autre-rapport", { id: photo.id }));
    await expect(saveReport(report, photo)).rejects.toThrow();
    expect(await db.reports.get(report.id)).toBeUndefined();
    expect(await db.reports.count()).toBe(0);
  });

  it("est atomique : si le rapport existe déjà, la photo n'est pas écrite", async () => {
    const { report, photo } = makeReportWithPhoto();
    await db.reports.add({ ...report, photoId: null, photoSha256: null });
    await expect(saveReport(report, photo)).rejects.toThrow();
    expect(await db.photos.count()).toBe(0);
  });

  it("refuse une photo incohérente avec le rapport", async () => {
    const report = makeReport();
    const photo = makePhoto("un-autre-id");
    await expect(saveReport({ ...report, photoId: photo.id, photoSha256: photo.sha256 }, photo)).rejects.toThrow();
    expect(await db.reports.count()).toBe(0);
  });

  it("enregistre un rapport sans photo", async () => {
    const report = makeReport();
    await saveReport(report);
    expect((await db.reports.get(report.id))?.photoId).toBeNull();
  });
});

describe("démarrage", () => {
  it("repasse les rapports `syncing` en `pending`", async () => {
    await saveReport(makeReport({ syncState: "syncing" }));
    await saveReport(makeReport({ syncState: "synced" }));
    expect(await resetInterruptedSyncs()).toBe(1);
    expect(await db.reports.where("syncState").equals("syncing").count()).toBe(0);
    expect(await db.reports.where("syncState").equals("pending").count()).toBe(1);
  });

  it("compte les rapports non envoyés par agent", async () => {
    await saveReport(makeReport({ agentId: "a" }));
    await saveReport(makeReport({ agentId: "a", syncState: "error" }));
    await saveReport(makeReport({ agentId: "b" }));
    await saveReport(makeReport({ agentId: "a", syncState: "synced" }));
    expect(await countUnsent("a")).toBe(2);
    expect(await countUnsent()).toBe(3);
  });

  it("génère un deviceId stable", async () => {
    const a = await getDeviceId();
    const b = await getDeviceId();
    expect(a).toBe(b);
    expect(a).toMatch(/^[0-9a-f-]{36}$/);
  });
});

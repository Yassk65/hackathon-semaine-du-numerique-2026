import { useState } from "react";
import { useNavigate } from "react-router";
import { useAgent } from "../auth/AgentContext";
import type { Category, Photo, VolumeEstimate } from "../db/types";
import { saveReport } from "../db/reports";
import { useGeoCapture } from "../geo/useGeoCapture";
import { PhotoCapture, type ProcessedPhoto } from "../photo/PhotoCapture";
import { buildReport } from "../report/build";
import { syncAfterSave } from "../sync/triggers";
import { GpsPanel } from "./GpsPanel";
import { CATEGORY_LABELS, VOLUME_LABELS } from "./labels";

const CATEGORIES = Object.keys(CATEGORY_LABELS) as Category[];
const VOLUMES = Object.keys(VOLUME_LABELS) as VolumeEstimate[];

export function NewReportScreen() {
  const agent = useAgent();
  const navigate = useNavigate();
  const gps = useGeoCapture(); // démarre immédiatement, en parallèle de la photo
  const [category, setCategory] = useState<Category | null>(null);
  const [volume, setVolume] = useState<VolumeEstimate | null>(null);
  const [note, setNote] = useState("");
  const [correctionRequested, setCorrectionRequested] = useState(false);
  const [photo, setPhoto] = useState<ProcessedPhoto | null>(null);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSave = !!category && !!volume && !saving && !photoBusy;

  async function onSave() {
    if (!category || !volume || photoBusy) return;
    setSaving(true);
    setError(null);
    try {
      const geo = gps.finish(); // fige la meilleure position obtenue jusqu'ici
      const report = buildReport(
        {
          category,
          volumeEstimate: volume,
          note,
          position: geo.best,
          correctionRequested,
          photo: photo ? { id: photo.id, sha256: photo.sha256 } : null,
        },
        agent,
      );
      const photoRow: Photo | null = photo
        ? {
            id: photo.id,
            reportId: report.id,
            blob: photo.blob,
            mime: "image/jpeg",
            width: photo.width,
            height: photo.height,
            sizeBytes: photo.sizeBytes,
            sha256: photo.sha256,
            blur: photo.blur,
            createdAt: report.createdAt,
          }
        : null;
      await saveReport(report, photoRow); // une seule transaction : rapport + photo, ou rien
      syncAfterSave();
      navigate("/signalements", { replace: true, state: { savedId: report.id } });
    } catch (e) {
      setError(`Enregistrement impossible : ${(e as Error).message}`);
      setSaving(false);
    }
  }

  return (
    <main>
      <GpsPanel
        state={gps.state}
        onRestart={gps.restart}
        correctionRequested={correctionRequested}
        onCorrectionChange={setCorrectionRequested}
      />

      <section className="card" aria-labelledby="cat-title">
        <h2 id="cat-title">Type de problème</h2>
        <div className="choices">
          {CATEGORIES.map((c) => (
            <button key={c} type="button" className="choice" aria-pressed={category === c} onClick={() => setCategory(c)}>
              {CATEGORY_LABELS[c]}
            </button>
          ))}
        </div>
      </section>

      <section className="card" aria-labelledby="vol-title">
        <h2 id="vol-title">Volume estimé</h2>
        <div className="choices three">
          {VOLUMES.map((v) => (
            <button key={v} type="button" className="choice" aria-pressed={volume === v} onClick={() => setVolume(v)}>
              {VOLUME_LABELS[v]}
            </button>
          ))}
        </div>
      </section>

      <PhotoCapture value={photo} onChange={setPhoto} onBusyChange={setPhotoBusy} />

      <label className="field card">
        Note (facultatif)
        <textarea value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="Repère, accès, détails…" />
      </label>

      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {!saving && (!category || !volume) && <p className="muted center">Choisissez le type et le volume pour enregistrer.</p>}
      {!saving && photoBusy && <p className="muted center">Validez la photo (ou « Sans photo ») avant d'enregistrer.</p>}

      <button type="button" className="btn big" disabled={!canSave} onClick={onSave}>
        {saving ? "Enregistrement…" : "Enregistrer"}
      </button>
    </main>
  );
}

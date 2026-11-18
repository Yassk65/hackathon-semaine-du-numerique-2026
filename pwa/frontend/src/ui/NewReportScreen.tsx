import { useState } from "react";
import { useNavigate } from "react-router";
import { useAgent } from "../auth/AgentContext";
import type { Category, VolumeEstimate } from "../db/types";
import { saveReport } from "../db/reports";
import { useGeoCapture } from "../geo/useGeoCapture";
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
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSave = !!category && !!volume && !saving;

  async function onSave() {
    if (!category || !volume) return;
    setSaving(true);
    setError(null);
    try {
      const geo = gps.finish(); // fige la meilleure position obtenue jusqu'ici
      const report = buildReport(
        { category, volumeEstimate: volume, note, position: geo.best, correctionRequested, photo: null },
        agent,
      );
      await saveReport(report);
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

      <label className="field card">
        Note (facultatif)
        <textarea value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} placeholder="Repère, accès, détails…" />
      </label>

      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
      {!canSave && !saving && <p className="muted center">Choisissez le type et le volume pour enregistrer.</p>}

      <button type="button" className="btn big" disabled={!canSave} onClick={onSave}>
        {saving ? "Enregistrement…" : "Enregistrer"}
      </button>
    </main>
  );
}

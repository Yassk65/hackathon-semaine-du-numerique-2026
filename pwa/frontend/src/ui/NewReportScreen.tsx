import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { useAgent } from "../auth/AgentContext";
import type { Category, Photo, VolumeEstimate } from "../db/types";
import { saveReport } from "../db/reports";
import { useGeoCapture } from "../geo/useGeoCapture";
import { clearExternalPicker, markExternalPicker } from "../lib/resume";
import { PhotoCapture, type ProcessedPhoto } from "../photo/PhotoCapture";
import { buildReport } from "../report/build";
import { clearDraft, loadDraft, saveDraft } from "../report/draft";
import { syncAfterSave } from "../sync/triggers";
import { GpsPanel } from "./GpsPanel";
import { CATEGORY_LABELS, VOLUME_LABELS } from "./labels";

const CATEGORIES = Object.keys(CATEGORY_LABELS) as Category[];
const VOLUMES = Object.keys(VOLUME_LABELS) as VolumeEstimate[];

export function NewReportScreen() {
  const agent = useAgent();
  const navigate = useNavigate();
  const location = useLocation();
  const resumedAfterKill = (location.state as { resumed?: boolean } | null)?.resumed === true;
  const gps = useGeoCapture(); // démarre immédiatement, en parallèle de la photo
  const [category, setCategory] = useState<Category | null>(null);
  const [volume, setVolume] = useState<VolumeEstimate | null>(null);
  const [note, setNote] = useState("");
  const [correctionRequested, setCorrectionRequested] = useState(false);
  const [photo, setPhoto] = useState<ProcessedPhoto | null>(null);
  const [photoBusy, setPhotoBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [restored, setRestored] = useState(false);
  const loadedRef = useRef(false); // pas de sauvegarde avant la restauration éventuelle

  // Restauration du brouillon (app fermée par Android pendant la photo, ou retour sur l'écran).
  useEffect(() => {
    let cancelled = false;
    void loadDraft(agent.agentId).then((d) => {
      if (cancelled) return;
      if (d) {
        setCategory(d.category);
        setVolume(d.volume);
        setNote(d.note);
        setCorrectionRequested(d.correctionRequested);
        setPhoto(d.photo);
        if (d.position) gps.seed(d.position);
        setRestored(true);
      }
      loadedRef.current = true;
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [agent.agentId]);

  const best = gps.state.best;
  const snapshot = useCallback(
    () => ({ agentId: agent.agentId, category, volume, note, correctionRequested, position: best, photo }),
    [agent.agentId, category, volume, note, correctionRequested, best, photo],
  );

  // Sauvegarde continue (300 ms après chaque changement).
  useEffect(() => {
    if (!loadedRef.current || saving) return;
    const t = setTimeout(() => void saveDraft(snapshot()), 300);
    return () => clearTimeout(t);
  }, [snapshot, saving]);

  /** Avant galerie / appareil photo du téléphone : sauvegarde immédiate + reprise possible. */
  const beforeExternalPicker = useCallback(() => {
    markExternalPicker(agent.agentId);
    void saveDraft(snapshot());
  }, [agent.agentId, snapshot]);

  // L'app a survécu au sélecteur (retour au premier plan) : la marque de reprise n'a plus lieu
  // d'être. Sinon une fermeture normale juste après éviterait le mot de passe.
  useEffect(() => {
    const onVis = () => {
      if (document.visibilityState === "visible") setTimeout(clearExternalPicker, 1500);
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  async function startOver() {
    await clearDraft();
    setCategory(null);
    setVolume(null);
    setNote("");
    setCorrectionRequested(false);
    setPhoto(null);
    setRestored(false);
    gps.restart();
  }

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
      await clearDraft();
      syncAfterSave();
      navigate("/signalements", { replace: true, state: { savedId: report.id } });
    } catch (e) {
      setError(`Enregistrement impossible : ${(e as Error).message}`);
      setSaving(false);
    }
  }

  return (
    <main>
      {restored && (
        <div className="notice" role="status" data-testid="draft-restored">
          {resumedAfterKill
            ? "L'application a été fermée par le téléphone pendant la photo. Votre signalement en cours a été restauré."
            : "Signalement en cours restauré (non enregistré)."}
          <button type="button" className="btn ghost small" onClick={() => void startOver()}>
            Recommencer à zéro
          </button>
        </div>
      )}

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

      <PhotoCapture
        value={photo}
        onChange={setPhoto}
        onBusyChange={setPhotoBusy}
        onBeforeExternalPicker={beforeExternalPicker}
        interruptedPicker={resumedAfterKill}
      />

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

import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { BlurStats } from "../db/types";
import { uuidv4 } from "../lib/uuid";
import { preloadDetectors } from "./detector";
import { composeMasked, detectZones, exportJpeg, loadWorkingImage, releaseCanvas, sha256Hex } from "./pipeline";
import { countByKind, normalizeRect, zoneAt, type Rect, type Zone } from "./zones";

export interface ProcessedPhoto {
  id: string;
  blob: Blob;
  width: number;
  height: number;
  sizeBytes: number;
  sha256: string;
  blur: BlurStats;
}

interface Props {
  value: ProcessedPhoto | null;
  onChange: (p: ProcessedPhoto | null) => void;
  /** true tant qu'une photo est en cours de traitement ou d'édition (enregistrement bloqué). */
  onBusyChange: (busy: boolean) => void;
}

type Phase =
  | { kind: "idle" }
  | { kind: "processing" }
  | { kind: "editing"; detector: "mediapipe" | "none"; autoFailed: boolean; error?: string }
  | { kind: "exporting" }
  | { kind: "failed"; message: string };

const COLORS: Record<Zone["kind"], string> = { face: "#ff1744", person: "#ff9100", vehicle: "#2979ff", manual: "#00e676" };
const TAP_PX = 12;

export function PhotoCapture({ value, onChange, onBusyChange }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const displayRef = useRef<HTMLCanvasElement>(null);
  const workRef = useRef<HTMLCanvasElement | null>(null); // image NON floutée : en mémoire seulement pendant l'édition
  const dragRef = useRef<{ x: number; y: number; id: number } | null>(null);
  const [draft, setDraft] = useState<Rect | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [zones, setZones] = useState<Zone[]>([]);
  const [thumbUrl, setThumbUrl] = useState<string | null>(null);

  // Modèles chargés à la demande : à l'ouverture de l'écran de signalement, pas au démarrage.
  useEffect(() => preloadDetectors(), []);

  useEffect(() => {
    onBusyChange(phase.kind === "processing" || phase.kind === "editing" || phase.kind === "exporting");
  }, [phase.kind, onBusyChange]);

  // Aperçu de la photo validée (déjà floutée).
  useEffect(() => {
    if (!value) {
      setThumbUrl(null);
      return;
    }
    const u = URL.createObjectURL(value.blob);
    setThumbUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [value]);

  const discardWork = useCallback(() => {
    releaseCanvas(workRef.current);
    workRef.current = null;
    releaseCanvas(displayRef.current);
    setZones([]);
    setDraft(null);
  }, []);

  useEffect(() => discardWork, [discardWork]); // démontage : on libère l'image non floutée

  // Rendu de l'aperçu : image masquée + contours des zones (les contours ne sont pas exportés).
  useEffect(() => {
    const work = workRef.current;
    const disp = displayRef.current;
    if (phase.kind !== "editing" || !work || !disp) return;
    disp.width = work.width;
    disp.height = work.height;
    const masked = composeMasked(work, zones);
    const g = disp.getContext("2d")!;
    g.drawImage(masked, 0, 0);
    releaseCanvas(masked);
    const lw = Math.max(3, Math.round(work.width / 320));
    for (const z of zones) {
      g.lineWidth = lw;
      g.setLineDash(z.enabled ? [] : [lw * 3, lw * 2]);
      g.strokeStyle = z.enabled ? COLORS[z.kind] : "#bdbdbd";
      g.strokeRect(z.x, z.y, z.w, z.h);
    }
    if (draft) {
      g.setLineDash([lw * 2, lw]);
      g.strokeStyle = COLORS.manual;
      g.strokeRect(draft.x, draft.y, draft.w, draft.h);
    }
    g.setLineDash([]);
  }, [phase.kind, zones, draft]);

  async function onFile(file: File | undefined) {
    if (inputRef.current) inputRef.current.value = ""; // ne pas garder de référence à l'original
    if (!file) return;
    discardWork();
    onChange(null);
    setPhase({ kind: "processing" });
    try {
      const work = await loadWorkingImage(file);
      workRef.current = work;
      const det = await detectZones(work);
      setZones(det.zones);
      setPhase({ kind: "editing", detector: det.detector, autoFailed: det.autoFailed, error: det.error });
    } catch (e) {
      discardWork();
      setPhase({ kind: "failed", message: `Photo impossible à traiter (${(e as Error).message}). Le signalement peut être enregistré sans photo.` });
    }
  }

  function toImage(e: ReactPointerEvent<HTMLCanvasElement>) {
    const c = e.currentTarget;
    const r = c.getBoundingClientRect();
    return { x: ((e.clientX - r.left) * c.width) / r.width, y: ((e.clientY - r.top) * c.height) / r.height };
  }

  function onPointerDown(e: ReactPointerEvent<HTMLCanvasElement>) {
    if (dragRef.current) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const p = toImage(e);
    dragRef.current = { ...p, id: e.pointerId };
  }

  function onPointerMove(e: ReactPointerEvent<HTMLCanvasElement>) {
    const d = dragRef.current;
    if (!d || d.id !== e.pointerId) return;
    const p = toImage(e);
    setDraft(Math.hypot(p.x - d.x, p.y - d.y) >= TAP_PX ? normalizeRect(d.x, d.y, p.x, p.y) : null);
  }

  function onPointerUp(e: ReactPointerEvent<HTMLCanvasElement>) {
    const d = dragRef.current;
    if (!d || d.id !== e.pointerId) return;
    dragRef.current = null;
    setDraft(null);
    const p = toImage(e);
    if (Math.hypot(p.x - d.x, p.y - d.y) < TAP_PX) {
      // Toucher une zone : retire une zone manuelle, désactive/réactive une zone détectée.
      const z = zoneAt(zones, p.x, p.y);
      if (!z) return;
      setZones((zs) => (z.kind === "manual" ? zs.filter((x) => x.id !== z.id) : zs.map((x) => (x.id === z.id ? { ...x, enabled: !x.enabled } : x))));
      return;
    }
    const r = normalizeRect(d.x, d.y, p.x, p.y);
    if (r.w >= TAP_PX && r.h >= TAP_PX) setZones((zs) => [...zs, { id: uuidv4(), kind: "manual", ...r, enabled: true }]);
  }

  async function validate() {
    const work = workRef.current;
    if (!work || phase.kind !== "editing") return;
    const { detector, autoFailed } = phase;
    setPhase({ kind: "exporting" });
    try {
      const masked = composeMasked(work, zones);
      const blob = await exportJpeg(masked); // réencodage canvas : aucune métadonnée EXIF
      const { width, height } = masked;
      releaseCanvas(masked);
      const sha256 = await sha256Hex(blob);
      const photo: ProcessedPhoto = {
        id: uuidv4(),
        blob,
        width,
        height,
        sizeBytes: blob.size,
        sha256,
        blur: { detector, autoFailed, ...countByKind(zones) },
      };
      discardWork(); // l'image non floutée n'existe plus nulle part
      onChange(photo);
      setPhase({ kind: "idle" });
    } catch (e) {
      discardWork();
      setPhase({ kind: "failed", message: `Export impossible (${(e as Error).message}). Le signalement peut être enregistré sans photo.` });
    }
  }

  function remove() {
    discardWork();
    onChange(null);
    setPhase({ kind: "idle" });
  }

  const counts = countByKind(zones);
  const total = counts.faces + counts.persons + counts.vehicles + counts.manualMasks;

  return (
    <section className="card" aria-labelledby="photo-title">
      <h2 id="photo-title">Photo (facultatif)</h2>
      <input
        ref={inputRef}
        id="photo-input"
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        aria-label="Prendre une photo"
        onChange={(e) => void onFile(e.target.files?.[0])}
      />

      {phase.kind === "processing" && (
        <p className="gps" role="status">
          <span className="spinner" aria-hidden="true" /> Floutage automatique sur l'appareil…
        </p>
      )}
      {phase.kind === "exporting" && <p role="status">Préparation de la photo floutée…</p>}
      {phase.kind === "failed" && (
        <p className="error-text" role="alert">
          {phase.message}
        </p>
      )}

      {phase.kind === "editing" && (
        <>
          {phase.autoFailed && (
            <p className="error-text" role="alert">
              Détection automatique indisponible : masquez vous-même les visages, personnes et plaques.
            </p>
          )}
          <p
            className="ok-text"
            data-testid="blur-summary"
            data-faces={counts.faces}
            data-persons={counts.persons}
            data-vehicles={counts.vehicles}
            data-manual={counts.manualMasks}
            aria-live="polite"
            style={{ margin: "0 0 8px" }}
          >
            {total} zone(s) masquée(s) : {counts.faces} visage(s) · {counts.persons} personne(s) · {counts.vehicles} véhicule(s) ·{" "}
            {counts.manualMasks} zone manuelle(s)
          </p>
          <div className="photo-stage">
            <canvas
              ref={displayRef}
              aria-label="Aperçu de la photo floutée, modifiable"
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerCancel={() => {
                dragRef.current = null;
                setDraft(null);
              }}
            />
          </div>
          <p className="muted" style={{ marginBottom: 8 }}>
            Glissez le doigt pour masquer une zone. Touchez une zone pour la retirer (ou la remettre).
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <button type="button" className="btn" onClick={() => void validate()}>
              Valider la photo
            </button>
            <div className="row">
              <label htmlFor="photo-input" className="btn secondary small">
                Reprendre
              </label>
              <button type="button" className="btn ghost small" onClick={remove}>
                Sans photo
              </button>
            </div>
          </div>
        </>
      )}

      {value && thumbUrl && phase.kind === "idle" && (
        <>
          <img className="thumb" src={thumbUrl} alt="Photo floutée validée" />
          <p className="muted" style={{ marginBottom: 8 }}>
            Floutée sur l'appareil, sans métadonnées ({Math.round(value.sizeBytes / 1024)} Ko).
          </p>
          <div className="row">
            <label htmlFor="photo-input" className="btn secondary small">
              Reprendre
            </label>
            <button type="button" className="btn ghost small" onClick={remove}>
              Supprimer
            </button>
          </div>
        </>
      )}

      {(phase.kind === "idle" || phase.kind === "failed") && !value && (
        <label htmlFor="photo-input" className="btn secondary">
          📷 Prendre une photo
        </label>
      )}
    </section>
  );
}

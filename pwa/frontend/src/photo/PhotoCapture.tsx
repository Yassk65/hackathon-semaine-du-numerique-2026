import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import type { BlurStats } from "../db/types";
import { uuidv4 } from "../lib/uuid";
import { ensureOfflineAssets, formatMo, getOfflineState } from "../offline/assets";
import { useOfflineState } from "../offline/useOfflineState";
import { CameraCapture } from "./CameraCapture";
import { loadDetectors, releaseDetectors } from "./detector";
import {
  composeMasked,
  DEFAULT_CONFIG,
  detectZones,
  exportJpeg,
  loadWorkingImage,
  releaseCanvas,
  sha256Hex,
  type DetectionStep,
} from "./pipeline";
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
  /**
   * Juste avant d'ouvrir la galerie ou l'appareil photo du téléphone (l'app passe en arrière-plan
   * et Android peut la fermer) : sauvegarder le brouillon et préparer la reprise.
   */
  onBeforeExternalPicker?: () => void;
  /** Le sélecteur précédent a été interrompu par une fermeture de l'app : message d'aide. */
  interruptedPicker?: boolean;
}

type Phase =
  | { kind: "idle" }
  | { kind: "processing"; step?: Step }
  | { kind: "editing"; detector: "mediapipe" | "none"; autoFailed: boolean; error?: string }
  | { kind: "exporting" }
  | { kind: "failed"; message: string };

const COLORS: Record<Zone["kind"], string> = {
  face: "#ff1744",
  person: "#ff9100",
  vehicle: "#2979ff",
  plate: "#d500f9",
  manual: "#00e676",
};
const TAP_PX = 12;
type Step = DetectionStep | "download" | "decode";
const STEP_LABELS: Record<Step, string> = {
  download: "Téléchargement des modèles de floutage (une seule fois)…",
  decode: "Ouverture de la photo…",
  models: "Préparation des modèles…",
  faces: "Recherche des visages…",
  objects: "Recherche des personnes et véhicules…",
  plates: "Recherche des plaques…",
};
type Source = "camera" | "gallery" | "native";

export function PhotoCapture({ value, onChange, onBusyChange, onBeforeExternalPicker, interruptedPicker }: Props) {
  const nativeRef = useRef<HTMLInputElement>(null);
  const galleryRef = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<Source>("camera");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const offline = useOfflineState();
  const displayRef = useRef<HTMLCanvasElement>(null);
  const workRef = useRef<HTMLCanvasElement | null>(null); // image NON floutée : en mémoire seulement pendant l'édition
  const dragRef = useRef<{ x: number; y: number; id: number } | null>(null);
  const [draft, setDraft] = useState<Rect | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const [zones, setZones] = useState<Zone[]>([]);
  const [thumbUrl, setThumbUrl] = useState<string | null>(null);

  // Modèles préchargés pendant que l'agent cadre sa photo, s'ils sont déjà en cache.
  const offlineReady = offline.kind === "ready";
  useEffect(() => {
    if (offlineReady && cameraOpen) void loadDetectors(DEFAULT_CONFIG).catch(() => undefined);
  }, [offlineReady, cameraOpen]);

  // App en arrière-plan (galerie, appareil photo du téléphone, autre app) : on libère la mémoire
  // des modèles pour réduire le risque qu'Android ferme l'app.
  useEffect(() => {
    const onVis = () => {
      if (document.visibilityState === "hidden") void releaseDetectors();
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  useEffect(() => {
    onBusyChange(phase.kind === "processing" || phase.kind === "editing" || phase.kind === "exporting" || cameraOpen);
  }, [phase.kind, cameraOpen, onBusyChange]);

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

  /** Floutage d'une image de travail (≤ 1280 px), quelle que soit sa provenance. */
  async function processWork(work: HTMLCanvasElement) {
    workRef.current = work;
    try {
      // Fichiers de floutage pas encore en cache : on finit de les télécharger (progression affichée).
      // Sans réseau, on continue : plaques + masque manuel.
      if (getOfflineState().kind !== "ready" && navigator.onLine) {
        setPhase({ kind: "processing", step: "download" });
        await ensureOfflineAssets();
      }
      const det = await detectZones(work, DEFAULT_CONFIG, (step) => setPhase({ kind: "processing", step }));
      setZones(det.zones);
      setPhase({ kind: "editing", detector: det.detector, autoFailed: det.autoFailed, error: det.error });
    } catch (e) {
      discardWork();
      setPhase({ kind: "failed", message: `Photo impossible à traiter (${(e as Error).message}). Le signalement peut être enregistré sans photo.` });
    }
  }

  function start(from: Source) {
    discardWork();
    onChange(null);
    setSource(from);
  }

  async function onFile(file: File | undefined, from: Source) {
    // Ne pas garder de référence à l'original
    if (nativeRef.current) nativeRef.current.value = "";
    if (galleryRef.current) galleryRef.current.value = "";
    if (!file) return;
    start(from);
    setPhase({ kind: "processing", step: "decode" });
    let work: HTMLCanvasElement;
    try {
      work = await loadWorkingImage(file);
    } catch (e) {
      setPhase({ kind: "failed", message: `Photo impossible à ouvrir (${(e as Error).message}). Essayez une autre photo ou enregistrez sans photo.` });
      return;
    }
    await processWork(work);
  }

  function onCameraCapture(work: HTMLCanvasElement) {
    setCameraOpen(false);
    start("camera");
    setPhase({ kind: "processing", step: "models" });
    void processWork(work);
  }

  function openCamera() {
    setCameraError(null);
    setCameraOpen(true);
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
  const total = counts.faces + counts.persons + counts.vehicles + counts.plates + counts.manualMasks;
  const busy = phase.kind === "processing" || phase.kind === "exporting";
  const retake = !!value || phase.kind === "editing";

  /** Caméra intégrée (l'app reste ouverte) ou, à défaut, appareil photo du téléphone ; plus la galerie. */
  const pickers = (small: boolean) => (
    <div className="row">
      {cameraError ? (
        <label
          htmlFor="photo-native"
          className={`btn secondary${small ? " small" : ""}`}
          aria-disabled={busy}
          onClick={() => onBeforeExternalPicker?.()}
        >
          📷 {retake ? "Reprendre" : "Appareil photo"}
        </label>
      ) : (
        <button type="button" className={`btn secondary${small ? " small" : ""}`} disabled={busy} onClick={openCamera}>
          📷 {retake ? "Reprendre" : "Prendre une photo"}
        </button>
      )}
      <label
        htmlFor="photo-gallery"
        className={`btn secondary${small ? " small" : ""}`}
        aria-disabled={busy}
        onClick={() => onBeforeExternalPicker?.()}
      >
        🖼️ Importer
      </label>
    </div>
  );

  return (
    <section className="card" aria-labelledby="photo-title">
      <h2 id="photo-title">Photo (facultatif)</h2>
      <input
        ref={nativeRef}
        id="photo-native"
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        aria-label="Appareil photo du téléphone"
        disabled={busy}
        onChange={(e) => void onFile(e.target.files?.[0], "native")}
      />
      <input
        ref={galleryRef}
        id="photo-gallery"
        type="file"
        accept="image/jpeg,image/png,image/webp,image/*"
        className="sr-only"
        aria-label="Importer une photo"
        disabled={busy}
        onChange={(e) => void onFile(e.target.files?.[0], "gallery")}
      />

      {cameraOpen && (
        <CameraCapture
          onCapture={onCameraCapture}
          onCancel={() => setCameraOpen(false)}
          onUnavailable={(reason) => {
            setCameraOpen(false);
            setCameraError(reason);
          }}
        />
      )}

      {interruptedPicker && phase.kind === "idle" && !value && (
        <p className="notice" role="status">
          Le téléphone a fermé l'application pendant le choix de la photo (mémoire insuffisante). Votre saisie est
          conservée : reprenez la photo.
        </p>
      )}
      {cameraError && phase.kind === "idle" && (
        <p className="muted" role="status">
          {cameraError} Utilisez « Appareil photo » (appareil du téléphone) ou « Importer ». Pour réactiver la caméra
          intégrée : réglages du site dans Chrome → Caméra → Autoriser.
        </p>
      )}

      {phase.kind === "processing" && (
        <div className="progress-line" role="status" aria-live="polite">
          <p className="gps" style={{ margin: 0 }}>
            <span className="spinner" aria-hidden="true" /> Floutage sur l'appareil – {STEP_LABELS[phase.step ?? "decode"]}
          </p>
          {phase.step === "download" && offline.kind === "downloading" && (
            <>
              <progress max={offline.total} value={offline.loaded} aria-label="Téléchargement des modèles" />
              <span className="muted">
                {formatMo(offline.loaded)} / {formatMo(offline.total)} ({Math.floor((offline.loaded / offline.total) * 100)} %)
              </span>
            </>
          )}
        </div>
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
              {offlineReady
                ? "Détection automatique indisponible sur cet appareil"
                : "Modèles de floutage pas encore téléchargés (réseau nécessaire une fois)"}{" "}
              : masquez vous-même les visages et personnes. Les plaques détectées sont déjà masquées.
            </p>
          )}
          {source === "gallery" && (
            <p className="muted" style={{ margin: "0 0 8px" }}>
              Photo importée : vérifiez qu'elle a bien été prise à l'endroit signalé. Ses métadonnées (date, GPS,
              appareil) sont supprimées.
            </p>
          )}
          <p
            className="ok-text"
            data-testid="blur-summary"
            data-faces={counts.faces}
            data-persons={counts.persons}
            data-vehicles={counts.vehicles}
            data-plates={counts.plates}
            data-manual={counts.manualMasks}
            aria-live="polite"
            style={{ margin: "0 0 8px" }}
          >
            {total} zone(s) masquée(s) : {counts.faces} visage(s) · {counts.persons} personne(s) · {counts.vehicles} véhicule(s) ·{" "}
            {counts.plates} plaque(s) · {counts.manualMasks} zone manuelle(s)
          </p>
          <p className="muted" style={{ margin: "0 0 8px" }}>
            Vérifiez l'aperçu : la détection automatique peut oublier un visage ou une plaque lointaine.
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
            {pickers(true)}
            <button type="button" className="btn ghost small" onClick={remove}>
              Sans photo
            </button>
          </div>
        </>
      )}

      {value && thumbUrl && phase.kind === "idle" && (
        <>
          <img className="thumb" src={thumbUrl} alt="Photo floutée validée" />
          <p className="muted" style={{ marginBottom: 8 }}>
            Floutée sur l'appareil, sans métadonnées ({Math.round(value.sizeBytes / 1024)} Ko).
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {pickers(true)}
            <button type="button" className="btn ghost small" onClick={remove}>
              Supprimer la photo
            </button>
          </div>
        </>
      )}

      {(phase.kind === "idle" || phase.kind === "failed") && !value && pickers(false)}
    </section>
  );
}

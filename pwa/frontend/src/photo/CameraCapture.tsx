import { useEffect, useRef, useState } from "react";
import { workingImageFromVideo } from "./pipeline";

interface Props {
  /** Image de travail (≤ 1280 px) prise depuis le flux vidéo. */
  onCapture: (work: HTMLCanvasElement) => void;
  onCancel: () => void;
  /** Caméra intégrée impossible (permission refusée, pas de caméra…) : proposer l'appareil photo du téléphone. */
  onUnavailable: (reason: string) => void;
}

function reasonFor(e: unknown): string {
  const name = (e as Error)?.name;
  if (name === "NotAllowedError" || name === "SecurityError") return "Accès à la caméra refusé.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "Aucune caméra disponible.";
  if (name === "NotReadableError") return "La caméra est utilisée par une autre application.";
  return "Caméra intégrée indisponible.";
}

/**
 * Appareil photo intégré à l'app (getUserMedia) : l'app reste au premier plan, Android n'a donc pas
 * de raison de la fermer, contrairement à l'appareil photo du téléphone.
 */
export function CameraCapture({ onCapture, onCancel, onUnavailable }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [ready, setReady] = useState(false);
  const [shooting, setShooting] = useState(false);

  const stop = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  useEffect(() => {
    let cancelled = false;
    if (!navigator.mediaDevices?.getUserMedia) {
      onUnavailable("Caméra intégrée non prise en charge par ce navigateur.");
      return;
    }
    navigator.mediaDevices
      .getUserMedia({
        audio: false,
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 }, height: { ideal: 1440 } },
      })
      .then(async (stream) => {
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        const v = videoRef.current;
        if (!v) return;
        v.srcObject = stream;
        await v.play().catch(() => undefined);
        if (!cancelled) setReady(true);
      })
      .catch((e) => {
        if (!cancelled) onUnavailable(reasonFor(e));
      });
    return () => {
      cancelled = true;
      stop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function shoot() {
    const v = videoRef.current;
    if (!v || !ready || shooting) return;
    setShooting(true);
    try {
      const work = workingImageFromVideo(v);
      stop(); // caméra libérée tout de suite
      if (videoRef.current) videoRef.current.srcObject = null;
      onCapture(work);
    } catch (e) {
      setShooting(false);
      onUnavailable(reasonFor(e));
    }
  }

  return (
    <div className="camera" role="dialog" aria-modal="true" aria-label="Appareil photo">
      <video ref={videoRef} playsInline muted autoPlay className="camera-video" aria-label="Aperçu de la caméra" />
      {!ready && (
        <p className="camera-wait" role="status">
          <span className="spinner" aria-hidden="true" /> Ouverture de la caméra…
        </p>
      )}
      <div className="camera-bar">
        <button
          type="button"
          className="btn ghost small camera-cancel"
          onClick={() => {
            stop();
            onCancel();
          }}
        >
          Annuler
        </button>
        <button type="button" className="camera-shutter" onClick={shoot} disabled={!ready || shooting} aria-label="Prendre la photo" />
        <span style={{ width: 96 }} aria-hidden="true" />
      </div>
    </div>
  );
}

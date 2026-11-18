import { useEffect, useRef, useState } from "react";
import { GeoCapture, type GeoState } from "./geoCapture";

/** Démarre la capture GPS au montage de l'écran « Signaler », l'arrête au démontage. */
export function useGeoCapture() {
  const [state, setState] = useState<GeoState>({ status: "idle", best: null, startedAt: null });
  const ref = useRef<GeoCapture | null>(null);

  useEffect(() => {
    const cap = new GeoCapture(setState);
    ref.current = cap;
    cap.start();
    return () => cap.stop();
  }, []);

  return {
    state,
    restart: () => ref.current?.start(),
    /** Fige la meilleure position (au moment d'enregistrer). */
    finish: () => {
      ref.current?.finish();
      return ref.current?.state ?? state;
    },
  };
}

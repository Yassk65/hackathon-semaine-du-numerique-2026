/**
 * Banc d'essai du floutage (dev uniquement, page /bench.html servie par `pnpm dev`).
 * window.__bench(files, cfg) -> zones détectées, temps, et images annotées (data URL).
 */
import type { DetectorConfig } from "./detector";
import { composeMasked, detectZones, loadWorkingImage, releaseCanvas } from "./pipeline";
import type { Zone } from "./zones";

const COLORS: Record<Zone["kind"], string> = { face: "#ff1744", person: "#ff9100", vehicle: "#2979ff", plate: "#d500f9", manual: "#00e676" };

async function run(files: File[], cfg: DetectorConfig) {
  const out = [];
  for (const f of files) {
    const work = await loadWorkingImage(f);
    const det = await detectZones(work, cfg);
    const masked = composeMasked(work, det.zones);
    const g = masked.getContext("2d")!;
    g.lineWidth = 3;
    for (const z of det.zones) {
      g.strokeStyle = COLORS[z.kind];
      g.strokeRect(z.x, z.y, z.w, z.h);
    }
    const url = masked.toDataURL("image/jpeg", 0.7);
    out.push({
      name: f.name,
      timings: det.timings,
      error: det.error,
      counts: {
        face: det.zones.filter((z) => z.kind === "face").length,
        person: det.zones.filter((z) => z.kind === "person").length,
        vehicle: det.zones.filter((z) => z.kind === "vehicle").length,
        plate: det.zones.filter((z) => z.kind === "plate").length,
      },
      url,
    });
    releaseCanvas(masked);
    releaseCanvas(work);
  }
  return out;
}

(window as unknown as { __bench: typeof run }).__bench = run;
document.getElementById("out")!.textContent = "prêt";

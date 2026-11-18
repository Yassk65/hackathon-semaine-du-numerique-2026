import { describe, expect, it } from "vitest";
import { detectPlates } from "./plates";

/** Image RGBA synthétique, fond texturé doux. */
function image(w: number, h: number) {
  const data = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const v = 90 + ((x + y) % 7); // légère texture, pas de contours francs
      data[i] = data[i + 1] = data[i + 2] = v;
      data[i + 3] = 255;
    }
  const fill = (x0: number, y0: number, x1: number, y1: number, v: number) => {
    for (let y = y0; y < y1; y++)
      for (let x = x0; x < x1; x++) {
        const i = (y * w + x) * 4;
        data[i] = data[i + 1] = data[i + 2] = v;
      }
  };
  return { img: { data, width: w, height: h }, fill };
}

describe("détection de plaques", () => {
  it("repère une plaque blanche avec 7 caractères sombres", () => {
    const { img, fill } = image(640, 480);
    fill(260, 300, 420, 345, 235); // plaque 160×45
    for (let k = 0; k < 7; k++) fill(270 + k * 21, 308, 270 + k * 21 + 8, 337, 25); // caractères
    const plates = detectPlates(img);
    expect(plates.length).toBeGreaterThanOrEqual(1);
    const p = plates[0];
    expect(p.x).toBeLessThanOrEqual(272);
    expect(p.x + p.w).toBeGreaterThanOrEqual(400);
    expect(p.y).toBeGreaterThanOrEqual(290);
    expect(p.y + p.h).toBeLessThanOrEqual(350);
  });

  it("ignore une image sans texte et un simple rectangle uni", () => {
    const { img, fill } = image(640, 480);
    expect(detectPlates(img)).toEqual([]);
    fill(200, 200, 400, 260, 240); // rectangle clair sans caractères
    expect(detectPlates(img)).toEqual([]);
  });
});

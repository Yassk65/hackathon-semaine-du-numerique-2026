import { describe, expect, it } from "vitest";
import { blockSize, countByKind, dedupe, padAndClamp, tiles, zoneAt, type Zone } from "./zones";

const z = (kind: Zone["kind"], x: number, y: number, w: number, h: number, enabled = true): Zone => ({
  id: `${kind}-${x}-${y}`,
  kind,
  x,
  y,
  w,
  h,
  enabled,
});

describe("zones de masquage", () => {
  it("élargit les boîtes et reste dans l'image", () => {
    expect(padAndClamp({ x: 10, y: 10, w: 100, h: 100 }, 0.3, 1000, 1000)).toEqual({ x: 0, y: 0, w: 140, h: 140 });
    expect(padAndClamp({ x: 950, y: 950, w: 100, h: 100 }, 0, 1000, 1000)).toEqual({ x: 950, y: 950, w: 50, h: 50 });
  });

  it("fusionne les doublons issus des tuiles", () => {
    const out = dedupe([z("face", 100, 100, 50, 50), z("face", 102, 101, 48, 50), z("vehicle", 100, 100, 50, 50)]);
    expect(out).toHaveLength(2);
  });

  it("couvre toute l'image avec les tuiles", () => {
    const t = tiles(1280, 960, 3);
    expect(t).toHaveLength(9);
    const maxX = Math.max(...t.map((r) => r.x + r.w));
    const maxY = Math.max(...t.map((r) => r.y + r.h));
    expect(maxX).toBe(1280);
    expect(maxY).toBe(960);
    expect(Math.min(...t.map((r) => r.x))).toBe(0);
  });

  it("pixellisation forte : au plus ~6 blocs sur le petit côté", () => {
    expect(blockSize({ x: 0, y: 0, w: 120, h: 300 })).toBe(20);
    expect(blockSize({ x: 0, y: 0, w: 20, h: 20 })).toBe(8);
  });

  it("sélectionne la plus petite zone sous le doigt et compte les zones actives", () => {
    const zones = [z("person", 0, 0, 200, 400), z("face", 50, 20, 60, 60), z("vehicle", 300, 300, 50, 50, false), z("manual", 0, 0, 10, 10)];
    expect(zoneAt(zones, 70, 40)?.kind).toBe("face");
    expect(zoneAt(zones, 150, 300)?.kind).toBe("person");
    expect(countByKind(zones)).toEqual({ faces: 1, persons: 1, vehicles: 0, plates: 0, manualMasks: 1 });
  });
});

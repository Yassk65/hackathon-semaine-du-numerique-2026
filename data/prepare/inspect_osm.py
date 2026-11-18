"""Résumé de l'instantané OSM : réseau (revêtement, connexité), limites admin, lieux.

    cd backend && .venv/Scripts/python ../data/prepare/inspect_osm.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))

import numpy as np

from app import config
from app.geo import reseau as rs
from app.params.loader import charger


def main() -> None:
    t0 = time.perf_counter()
    r = rs.charger()
    print(f"Chargement réseau : {time.perf_counter() - t0:.1f} s")
    print(json.dumps(r.resume(), ensure_ascii=False, indent=1))

    for scenario in (None, "saison_pluies"):
        p = charger(scenario)
        t0 = time.perf_counter()
        masque = r.composante_principale(p)
        print(f"[{scenario or 'reference'}] composante principale : {masque.mean():.1%} des nœuds "
              f"({time.perf_counter() - t0:.1f} s)")
        rng = np.random.default_rng(0)
        o, s, e, n = p.zone.bbox
        lon, lat = rng.uniform(o, e, 150), rng.uniform(s, n, 150)
        idx, d = r.noeuds_proches(lon, lat, p)
        t0 = time.perf_counter()
        m = r.temps_s(idx, idx, p)
        print(f"  matrice 150×150 : {time.perf_counter() - t0:.2f} s, médiane {np.median(m) / 60:.1f} min, "
              f"inaccessibles {np.isinf(m).mean():.1%}, accrochage médian {np.median(d):.0f} m")

    for motif in ("limites_admin_*.geojson", "lieux_*.geojson"):
        fichiers = sorted(config.SNAPSHOTS_DIR.glob(motif))
        if not fichiers:
            continue
        fc = json.loads(fichiers[-1].read_text(encoding="utf-8"))
        print(f"\n{fichiers[-1].name} : {len(fc['features'])} objets")
        if motif.startswith("limites"):
            lignes = sorted({(f["properties"].get("admin_level"), f["properties"].get("name"))
                             for f in fc["features"]}, key=lambda x: (str(x[0]), str(x[1])))
            for niveau, nom in lignes:
                print(f"  niveau {niveau} : {nom}")
        else:
            from collections import Counter

            print("  ", dict(Counter(f["properties"].get("amenity") or f["properties"].get("landuse")
                                     for f in fc["features"])))


if __name__ == "__main__":
    main()

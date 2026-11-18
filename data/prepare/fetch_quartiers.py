"""Instantané OSM des noms de quartiers et secteurs de Ouagadougou (pour le géocodage approximatif).

    cd backend && .venv/Scripts/python ../data/prepare/fetch_quartiers.py

Sortie : data/snapshots/quartiers_<date>.geojson (points, ODbL). Utilisé par app/ai/geocodage.py.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app import config  # noqa: E402
from app.params.loader import charger  # noqa: E402

PLACES = ["suburb", "quarter", "neighbourhood", "village", "hamlet", "locality"]


def main() -> None:
    import osmnx as ox

    o, s, e, n = charger().zone.bbox
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(config.CACHE_DIR / "osmnx")
    lieux = ox.features_from_bbox((o, s, e, n), tags={"place": PLACES})
    colonnes = [c for c in ("name", "place", "alt_name", "old_name", "geometry") if c in lieux.columns]
    lieux = lieux[colonnes].copy()
    lieux = lieux[lieux["name"].notna()]
    lieux["geometry"] = lieux.geometry.representative_point()
    cible = config.SNAPSHOTS_DIR / f"quartiers_{date.today().isoformat()}.geojson"
    lieux.to_file(cible, driver="GeoJSON")
    print(f"{len(lieux)} quartiers ou secteurs → {cible}")


if __name__ == "__main__":
    main()

"""Empreintes de bâtiments Google Open Buildings (v3) sur l'emprise de Ouagadougou.

    cd backend && .venv/Scripts/python -m pip install -e ".[geo]"
    .venv/Scripts/python ../data/prepare/fetch_open_buildings.py [--confiance 0.75]

Le jeu est publié par tuiles S2 de niveau 4 (fichiers CSV gzip de plusieurs centaines de Mo).
Le script lit chaque tuile EN FLUX et ne garde que les bâtiments dans la bbox et au-dessus du seuil
de confiance → data/snapshots/open_buildings_<date>.csv (lat, lon, aire_m2, confiance, plus_code).

⚠️ À VÉRIFIER avant de lancer : l'URL de base et le nommage des tuiles ci-dessous (cf. la page
officielle du jeu Open Buildings). Vérifier aussi la licence (indiquée sur cette page) et la
reporter dans docs/ avec l'attribution.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import sys
import urllib.request
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from app import config
from app.params.loader import charger

URL_BASE = "https://storage.googleapis.com/open-buildings-data/v3/polygons_s2_level_4_gzip/{token}_buildings.csv.gz"


def tuiles_s2(bbox: tuple[float, float, float, float]) -> list[str]:
    import s2sphere

    o, s, e, n = bbox
    rect = s2sphere.LatLngRect.from_point_pair(s2sphere.LatLng.from_degrees(s, o), s2sphere.LatLng.from_degrees(n, e))
    couv = s2sphere.RegionCoverer()
    couv.min_level = couv.max_level = 4
    return sorted({c.to_token() for c in couv.get_covering(rect)})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--confiance", type=float, default=0.75, help="seuil de confiance minimal (0–1)")
    args = ap.parse_args()

    params = charger()
    o, s, e, n = params.zone.bbox
    config.SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    cible = config.SNAPSHOTS_DIR / f"open_buildings_{date.today().isoformat()}.csv"
    gardes = 0
    with cible.open("w", newline="", encoding="utf-8") as sortie:
        w = csv.writer(sortie)
        w.writerow(["lat", "lon", "aire_m2", "confiance", "plus_code"])
        for token in tuiles_s2(params.zone.bbox):
            url = URL_BASE.format(token=token)
            print(f"Tuile {token} : {url}")
            with urllib.request.urlopen(url) as rep, gzip.open(rep, "rt", encoding="utf-8") as flux:
                lecteur = csv.DictReader(flux)
                for ligne in lecteur:
                    lat, lon = float(ligne["latitude"]), float(ligne["longitude"])
                    if not (o <= lon <= e and s <= lat <= n):
                        continue
                    conf = float(ligne["confidence"])
                    if conf < args.confiance:
                        continue
                    w.writerow([lat, lon, ligne["area_in_meters"], conf, ligne.get("full_plus_code", "")])
                    gardes += 1
    print(f"{gardes} bâtiments gardés → {cible}")


if __name__ == "__main__":
    main()

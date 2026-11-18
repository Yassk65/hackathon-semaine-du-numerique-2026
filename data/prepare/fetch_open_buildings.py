"""Bâtiments Google Open Buildings (v3) sur l'emprise de la commune → instantané daté.

    cd backend
    .venv\\Scripts\\python ..\\data\\prepare\\fetch_open_buildings.py            # télécharge puis filtre
    .venv\\Scripts\\python ..\\data\\prepare\\fetch_open_buildings.py --sans-telechargement   # filtre seulement

Source : https://sites.research.google/open-buildings/ — jeu v3, variante « points » (centroïde, surface,
confiance, plus code) publiée par tuiles S2 de niveau 4. Pour Ouagadougou : une seule tuile, `0e3`
(≈ 366 Mo, contre ≈ 1 348 Mo pour la variante « polygones »). Licence : CC BY 4.0 ou ODbL 1.0, au choix
de l'utilisateur ; attribution « Google Open Buildings ».

1. Téléchargement REPRENABLE (en-tête HTTP Range) dans data/raw/open_buildings/ (non versionné).
2. Filtrage local : bbox de la commune (`zone.bbox`) et confiance ≥ `demande.confiance_min`.
3. Sorties dans data/snapshots/ :
   - open_buildings_<date>.csv  (lat, lon, aire_m2, confiance, plus_code) — format lisible ;
   - open_buildings_<date>.npz  (lon, lat, aire_m2, confiance) — chargement rapide par le planificateur ;
   - open_buildings_<date>.json — métadonnées (source, tuile, seuil, effectifs, licence).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from app import config  # noqa: E402
from app.params.loader import charger  # noqa: E402

VERSION = "v3"
VARIANTE = "points_s2_level_4_gzip"
URL_BASE = "https://storage.googleapis.com/open-buildings-data/{version}/{variante}/{token}_buildings.csv.gz"
BRUT_DIR = config.DATA_DIR / "raw" / "open_buildings"
LICENCE = "CC BY 4.0 ou ODbL 1.0 (au choix), attribution « Google Open Buildings »"
PAGE = "https://sites.research.google/open-buildings/"


def tuiles_s2(bbox: tuple[float, float, float, float]) -> list[str]:
    import s2sphere

    o, s, e, n = bbox
    rect = s2sphere.LatLngRect.from_point_pair(s2sphere.LatLng.from_degrees(s, o), s2sphere.LatLng.from_degrees(n, e))
    couv = s2sphere.RegionCoverer()
    couv.min_level = couv.max_level = 4
    return sorted({c.to_token() for c in couv.get_covering(rect)})


def taille_distante(url: str) -> int:
    with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
        return int(r.headers["Content-Length"])


def telecharger(url: str, cible: Path, max_mo: float) -> Path:
    """Téléchargement reprenable : on repart de la taille déjà présente sur le disque."""
    total = taille_distante(url)
    print(f"  {url}\n  taille : {total / 1e6:,.0f} Mo".replace(",", " "), flush=True)
    if total / 1e6 > max_mo:
        raise SystemExit(f"Fichier de {total / 1e6:.0f} Mo > --max-mo {max_mo:.0f} : relancer avec un plafond plus haut.")
    cible.parent.mkdir(parents=True, exist_ok=True)
    partiel = cible.with_suffix(cible.suffix + ".part")
    if cible.exists() and cible.stat().st_size == total:
        print("  déjà téléchargé.", flush=True)
        return cible
    essais = 0
    while True:
        deja = partiel.stat().st_size if partiel.exists() else 0
        if deja >= total:
            break
        req = urllib.request.Request(url, headers={"Range": f"bytes={deja}-"})
        try:
            with urllib.request.urlopen(req, timeout=60) as rep, partiel.open("ab") as f:
                t0, dernier = time.time(), 0.0
                while bloc := rep.read(1 << 20):
                    f.write(bloc)
                    deja += len(bloc)
                    if time.time() - dernier > 10:
                        dernier = time.time()
                        debit = (deja / 1e6) / max(time.time() - t0, 1e-3)
                        print(f"  {deja / 1e6:7.0f} / {total / 1e6:.0f} Mo ({100 * deja / total:5.1f} %)", flush=True)
            essais = 0
        except OSError as e:  # coupure réseau : on reprend là où on en était
            essais += 1
            if essais > 20:
                raise
            print(f"  coupure ({e}) : reprise dans 5 s…", flush=True)
            time.sleep(5)
    partiel.replace(cible)
    print("  téléchargement terminé.", flush=True)
    return cible


def filtrer(fichiers: list[Path], bbox, confiance_min: float, sortie_base: Path, tuiles: list[str]) -> dict:
    o, s, e, n = bbox
    lon, lat, aire, conf = [], [], [], []
    lus = 0
    with sortie_base.with_suffix(".csv").open("w", newline="", encoding="utf-8") as sortie:
        w = csv.writer(sortie)
        w.writerow(["lat", "lon", "aire_m2", "confiance", "plus_code"])
        for fichier in fichiers:
            with gzip.open(fichier, "rt", encoding="utf-8", newline="") as flux:
                for ligne in csv.DictReader(flux):
                    lus += 1
                    y, x = float(ligne["latitude"]), float(ligne["longitude"])
                    if not (o <= x <= e and s <= y <= n):
                        continue
                    c = float(ligne["confidence"])
                    if c < confiance_min:
                        continue
                    a = float(ligne["area_in_meters"])
                    w.writerow([f"{y:.6f}", f"{x:.6f}", f"{a:.1f}", f"{c:.3f}", ligne.get("full_plus_code", "")])
                    lon.append(x), lat.append(y), aire.append(a), conf.append(c)
    np.savez_compressed(sortie_base.with_suffix(".npz"), lon=np.asarray(lon, dtype=np.float64),
                        lat=np.asarray(lat, dtype=np.float64), aire_m2=np.asarray(aire, dtype=np.float32),
                        confiance=np.asarray(conf, dtype=np.float32))
    aires = np.asarray(aire)
    meta = {
        "source": "Google Open Buildings", "version": VERSION, "variante": VARIANTE, "page": PAGE,
        "tuiles_s2_niveau_4": tuiles, "licence": LICENCE, "extrait_le": date.today().isoformat(),
        "bbox": list(bbox), "confiance_min": confiance_min, "lignes_lues": lus, "batiments": len(aire),
        "surface_batie_m2": round(float(aires.sum()), 0),
        "aire_mediane_m2": round(float(np.median(aires)), 1) if len(aires) else None,
        "confiance_moyenne": round(float(np.mean(conf)), 3) if conf else None,
    }
    sortie_base.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    params = charger()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--confiance", type=float, default=params.demande.confiance_min,
                    help="seuil de confiance minimal (0–1), par défaut demande.confiance_min")
    ap.add_argument("--max-mo", type=float, default=500, help="refuse de télécharger un fichier plus gros")
    ap.add_argument("--sans-telechargement", action="store_true", help="filtrer les fichiers déjà présents")
    args = ap.parse_args()

    tuiles = tuiles_s2(params.zone.bbox)
    print(f"Tuiles S2 niveau 4 couvrant {params.zone.ville} : {', '.join(tuiles)}", flush=True)
    fichiers = []
    for t in tuiles:
        cible = BRUT_DIR / f"{t}_{VARIANTE}.csv.gz"
        if args.sans_telechargement:
            if not cible.exists():
                raise SystemExit(f"{cible} absent : relancer sans --sans-telechargement.")
        else:
            telecharger(URL_BASE.format(version=VERSION, variante=VARIANTE, token=t), cible, args.max_mo)
        fichiers.append(cible)

    config.SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    base = config.SNAPSHOTS_DIR / f"open_buildings_{date.today().isoformat()}"
    print("Filtrage (bbox de la commune, confiance)…", flush=True)
    meta = filtrer(fichiers, params.zone.bbox, args.confiance, base, tuiles)
    print(f"{meta['batiments']:,} bâtiments gardés sur {meta['lignes_lues']:,} lus → {base}.csv / .npz / .json"
          .replace(",", " "))
    attribution = config.SNAPSHOTS_DIR / f"ATTRIBUTION_open_buildings_{date.today().isoformat()}.txt"
    attribution.write_text(
        f"Bâtiments : Google Open Buildings {VERSION} ({PAGE}), licence {LICENCE}.\n"
        f"Tuile(s) S2 : {', '.join(tuiles)} ; extrait le {date.today().isoformat()} ; "
        f"emprise {tuple(params.zone.bbox)} ; confiance ≥ {args.confiance}.\n", encoding="utf-8")


if __name__ == "__main__":
    main()

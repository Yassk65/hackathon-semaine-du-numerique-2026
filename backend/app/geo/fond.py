"""Fond de carte HORS LIGNE, tiré de l'instantané OSM local (réseau routier + contour de la commune).

Le tableau de bord l'affiche automatiquement quand les tuiles openstreetmap.org ne répondent pas
(réseau absent ou lent le jour du jury). Une entité par classe de voie (MultiLineString), coordonnées
arrondies à 5 décimales (≈ 1 m) : quelques Mo, compressés par l'API.
Données © contributeurs OpenStreetMap (ODbL).
"""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np

from app import config
from app.geo.reseau import CLASSES, Reseau
from app.params.models import Parametres

# Classes regroupées pour le style (de la plus importante à la plus fine).
GROUPES = {
    "principale": {"motorway", "trunk", "primary"},
    "secondaire": {"secondary", "tertiary"},
    "locale": {"unclassified", "residential", "road", "living_street"},
    "piste": {"service", "track", "autre"},
}


def _lieux(reseau: Reseau) -> Path:
    return config.SNAPSHOTS_DIR / reseau.source.replace("routes_", "lieux_").replace(".graphml", ".geojson")


def construire(reseau: Reseau, params: Parametres) -> dict[str, Any]:
    from app.geo.zone import perimetre

    a, b = np.minimum(reseau.u, reseau.v), np.maximum(reseau.u, reseau.v)
    _, uniques = np.unique(a.astype(np.int64) * reseau.n + b, return_index=True)
    classes = reseau.classe[uniques] if reseau.classe is not None else np.full(len(uniques), CLASSES.index("autre"))
    lon = np.round(reseau.lon, 5)
    lat = np.round(reseau.lat, 5)
    features = []
    for groupe, noms in GROUPES.items():
        codes = [CLASSES.index(c) for c in noms]
        sel = uniques[np.isin(classes, codes)]
        lignes = [[[float(lon[reseau.u[e]]), float(lat[reseau.u[e]])], [float(lon[reseau.v[e]]), float(lat[reseau.v[e]])]]
                  for e in sel]
        if lignes:
            features.append({"type": "Feature", "geometry": {"type": "MultiLineString", "coordinates": lignes},
                             "properties": {"role": "route", "groupe": groupe, "segments": len(lignes)}})
    contour, origine = perimetre(params)
    features.append({"type": "Feature", "geometry": json.loads(json.dumps(contour.__geo_interface__)),
                     "properties": {"role": "commune", "nom": params.zone.ville, "origine": origine}})
    lieux = _lieux(reseau)
    if lieux.suffix == ".geojson" and lieux.is_file():
        for lieu in json.loads(lieux.read_bytes())["features"]:
            p = lieu["properties"]
            if p.get("amenity") not in {"marketplace", "hospital"} or not p.get("name"):
                continue
            if lieu["geometry"] and lieu["geometry"]["type"] == "Point":
                features.append({"type": "Feature", "geometry": lieu["geometry"],
                                 "properties": {"role": "repere", "nom": p["name"]}})
    return {"type": "FeatureCollection", "features": features,
            "metadata": {"source": reseau.source, "attribution": "© contributeurs OpenStreetMap (ODbL)"}}


def fichier(reseau: Reseau, params: Parametres) -> bytes:
    """GeoJSON du fond, mis en cache sur disque par instantané OSM."""
    cible = config.CACHE_DIR / f"fond_{reseau.source.replace('.graphml', '')}.geojson"
    lieux = _lieux(reseau)
    modifie = max(Path(__file__).stat().st_mtime_ns, lieux.stat().st_mtime_ns if lieux.is_file() else 0)
    if not cible.exists() or cible.stat().st_mtime_ns < modifie:
        cible.parent.mkdir(parents=True, exist_ok=True)
        contenu = json.dumps(construire(reseau, params), separators=(",", ":")).encode("utf-8")
        tmp = NamedTemporaryFile(dir=cible.parent, delete=False)
        temporaire = Path(tmp.name)
        try:
            with tmp:
                tmp.write(contenu)
            temporaire.replace(cible)
        finally:
            temporaire.unlink(missing_ok=True)
    return cible.read_bytes()

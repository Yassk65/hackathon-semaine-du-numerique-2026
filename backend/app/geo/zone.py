"""Zone d'étude : limites des arrondissements.

- Si `data/zone/arrondissements.geojson` existe (importé d'OSM par
  `data/prepare/fetch_osm.py`, puis vérifié), on l'utilise.
- Sinon : grille SYNTHÉTIQUE 4×3 sur la bbox, clairement étiquetée. La case centrale
  porte le nom de l'arrondissement par défaut pour que la démo fonctionne d'emblée.
"""

from __future__ import annotations

import json
from typing import Any

from shapely.geometry import Point, box, shape

from app import config
from app.domain import Origine
from app.params.models import Parametres

FICHIER_REEL = "arrondissements.geojson"


def arrondissements(params: Parametres) -> dict[str, Any]:
    chemin = config.ZONE_DIR / FICHIER_REEL
    if chemin.exists():
        return json.loads(chemin.read_text(encoding="utf-8"))
    return grille_synthetique(params)


def grille_synthetique(params: Parametres, colonnes: int = 4, lignes: int = 3) -> dict[str, Any]:
    o, s, e, n = params.zone.bbox
    dx, dy = (e - o) / colonnes, (n - s) / lignes
    features = []
    numero = 0
    centre = (lignes // 2, colonnes // 2)
    for i in range(lignes):
        for j in range(colonnes):
            numero += 1
            nom = params.zone.arrondissement_defaut if (i, j) == centre else f"Zone synthétique {numero:02d}"
            geom = box(o + j * dx, s + i * dy, o + (j + 1) * dx, s + (i + 1) * dy)
            features.append(
                {
                    "type": "Feature",
                    "geometry": geom.__geo_interface__,
                    "properties": {
                        "id": f"Z{numero:02d}",
                        "nom": nom,
                        "origine": Origine.SYNTHETIQUE.value,
                        "note": "Limites fictives — remplacer par les limites OSM vérifiées",
                    },
                }
            )
    return {"type": "FeatureCollection", "features": features}


def arrondissement_de(lon: float, lat: float, zones: dict[str, Any]) -> str | None:
    pt = Point(lon, lat)
    for f in zones["features"]:
        if shape(f["geometry"]).covers(pt):
            return f["properties"].get("nom")
    return None

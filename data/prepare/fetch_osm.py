"""Instantané OSM de Ouagadougou : réseau routier, limites administratives, lieux sensibles.

    cd backend && .venv/Scripts/python -m pip install -e ".[geo]"
    .venv/Scripts/python ../data/prepare/fetch_osm.py

Sorties (datées, dans data/snapshots/, non versionnées) :
- routes_<date>.graphml          graphe routable, avec `surface` et `tracktype` conservés
- limites_admin_<date>.geojson   candidats aux limites d'arrondissement → À VÉRIFIER À LA MAIN,
                                 puis copier la sélection dans data/zone/arrondissements.geojson
                                 (propriétés attendues : id, nom, origine="terrain" ou "estimee")
- lieux_<date>.geojson           marchés, écoles, centres de santé, gestion des déchets

Interroge l'API Overpass (service public partagé) : à lancer UNE fois, puis travailler sur l'instantané.
Données © contributeurs OpenStreetMap, licence ODbL — attribution obligatoire.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "backend"))

from app import config
from app.params.loader import charger

FILTRE_ROUTES = (
    '["highway"~"motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service|track|road'
    '|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link"]["access"!~"private|no"]'
)
LIEUX = {
    "amenity": ["marketplace", "school", "hospital", "clinic", "doctors", "waste_disposal", "waste_transfer_station",
                "recycling"],
    "landuse": ["landfill"],
}


def main() -> None:
    import osmnx as ox

    params = charger()
    o, s, e, n = params.zone.bbox
    jour = date.today().isoformat()
    sortie = config.SNAPSHOTS_DIR
    sortie.mkdir(parents=True, exist_ok=True)

    ox.settings.useful_tags_way = list({*ox.settings.useful_tags_way, "surface", "tracktype", "smoothness"})
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(config.CACHE_DIR / "osmnx")

    print("Réseau routier…")
    g = ox.graph_from_bbox((o, s, e, n), custom_filter=FILTRE_ROUTES, simplify=True, retain_all=False)
    ox.save_graphml(g, sortie / f"routes_{jour}.graphml")
    print(f"  {g.number_of_nodes()} nœuds, {g.number_of_edges()} arcs")

    print("Limites administratives…")
    lim = ox.features_from_bbox((o, s, e, n), tags={"boundary": "administrative"})
    lim = lim[lim.geometry.type.isin(["Polygon", "MultiPolygon"])]
    colonnes = [c for c in ("name", "admin_level", "ref", "geometry") if c in lim.columns]
    lim[colonnes].to_file(sortie / f"limites_admin_{jour}.geojson", driver="GeoJSON")
    if "admin_level" in lim.columns:
        print("  niveaux admin trouvés :", lim["admin_level"].value_counts().to_dict())

    print("Lieux sensibles…")
    lieux = ox.features_from_bbox((o, s, e, n), tags=LIEUX)
    colonnes = [c for c in ("name", "amenity", "landuse", "geometry") if c in lieux.columns]
    lieux = lieux[colonnes].copy()
    lieux["geometry"] = lieux.geometry.representative_point()
    lieux.to_file(sortie / f"lieux_{jour}.geojson", driver="GeoJSON")
    print(f"  {len(lieux)} lieux")

    (sortie / f"ATTRIBUTION_{jour}.txt").write_text(
        "Données © contributeurs OpenStreetMap, disponibles sous licence ODbL (https://www.openstreetmap.org/copyright).\n"
        f"Extraction Overpass du {jour}, emprise {params.zone.bbox}.\n",
        encoding="utf-8",
    )
    print(f"Terminé → {sortie}")


if __name__ == "__main__":
    main()

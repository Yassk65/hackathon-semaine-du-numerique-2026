# Instantanés de données (non versionnés)

Générés par `data/prepare/fetch_osm.py` et `data/prepare/fetch_open_buildings.py`.
Fichiers datés : on travaille sur un instantané figé, pas sur le service en direct.

- **OpenStreetMap** : © contributeurs OpenStreetMap, licence ODbL (routes, limites, lieux).
- **Google Open Buildings v3** (https://sites.research.google/open-buildings/) : licence **CC BY 4.0 ou ODbL 1.0**,
  au choix de l’utilisateur ; attribution « Google Open Buildings ». Variante « points » (centroïde, surface,
  confiance, plus code), tuile S2 de niveau 4 `0e3` (≈ 366 Mo, téléchargée dans `data/raw/open_buildings/`),
  filtrée sur la bbox de la commune et la confiance minimale (`demande.confiance_min`).
  - `open_buildings_<date>.csv` : lat, lon, aire_m2, confiance, plus_code ;
  - `open_buildings_<date>.npz` : mêmes colonnes en binaire, lu par le planificateur (`plan/demande.py`) ;
  - `open_buildings_<date>.json` : métadonnées (effectifs, seuil, emprise, licence) ;
  - `ATTRIBUTION_open_buildings_<date>.txt`.

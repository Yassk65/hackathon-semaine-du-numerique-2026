"""8.2 — Emplacements candidats par clustering de la demande.

HDBSCAN repère les foyers de demande (et ignore les mailles isolées), puis un K-Means pondéré par
le volume découpe chaque foyer en k = ⌈volume / capacité d'un point⌉ sous-zones équilibrées.
Les centres deviennent des candidats SUPPLÉMENTAIRES (étiquetés « IA ») que le placement
peut choisir ou non : le solveur reste juge, l'IA élargit seulement les options.
Utile surtout pour un nouveau quartier, où la grille régulière peut tomber à côté de l'habitat.
"""

from __future__ import annotations

import math

import numpy as np

from app.geo.util import ProjectionLocale
from app.params.models import Parametres
from app.plan.demande import Demande


def proposer(params: Parametres, demande: Demande, zones_cibles: set[str] | None = None) -> list[tuple[float, float]]:
    from sklearn.cluster import HDBSCAN, KMeans

    garde = np.ones(demande.n, dtype=bool) if not zones_cibles else np.isin(demande.zone, list(zones_cibles))
    if garde.sum() < 3:
        return []
    proj = ProjectionLocale(float(np.mean(demande.lon[garde])), float(np.mean(demande.lat[garde])))
    x, y = proj.xy(demande.lon[garde], demande.lat[garde])
    xy = np.column_stack((x, y))
    vol = demande.volume_precollecte_m3_j[garde]
    cap = params.points_regroupement.capacite_m3 / params.frequences.vidage_points_jours

    etiquettes = HDBSCAN(min_cluster_size=max(3, min(10, int(garde.sum()) // 4))).fit_predict(xy) \
        if garde.sum() >= 6 else np.zeros(int(garde.sum()), dtype=int)
    if not (set(etiquettes) - {-1}):  # habitat homogène (aucun foyer distinct) : un seul groupe
        etiquettes = np.zeros(len(etiquettes), dtype=int)
    centres: list[tuple[float, float]] = []
    for c in sorted(set(etiquettes) - {-1}):
        sel = etiquettes == c
        k = max(1, min(int(sel.sum()), math.ceil(vol[sel].sum() / cap)))
        km = KMeans(n_clusters=k, n_init=3, random_state=params.meta.graine)
        km.fit(xy[sel], sample_weight=np.maximum(vol[sel], 1e-6))
        lon, lat = proj.lonlat(km.cluster_centers_[:, 0], km.cluster_centers_[:, 1])
        centres += list(zip(lon.tolist(), lat.tolist(), strict=True))
    return centres

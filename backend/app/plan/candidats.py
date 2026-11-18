"""Emplacements candidats aux points de regroupement.

Un candidat est un nœud du réseau :
- dans le périmètre de la commune ;
- sur une voie accessible aux camions (classe ≤ `road` : pas de piste ni de voie de service) ;
- dans la composante routière principale POUR LE SCÉNARIO COURANT (pluies, fermetures).
On en garde un par carré de `espacement_candidats_m` (le mieux classé, puis le plus central),
plus les points existants (mairie) et ceux du plan précédent (stabilité).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import shapely

from app.geo.reseau import CLASSE_MAX_CAMION, Reseau
from app.geo.util import ProjectionLocale
from app.params.models import Parametres


@dataclass
class Candidats:
    noeud: np.ndarray
    lon: np.ndarray
    lat: np.ndarray
    existant: np.ndarray  # point déjà en service (mairie)
    precedent: np.ndarray  # ouvert dans le plan précédent
    nom: list[str] = field(default_factory=list)

    @property
    def n(self) -> int:
        return len(self.noeud)


def generer(
    params: Parametres,
    reseau: Reseau,
    perimetre,
    precedents: list[tuple[float, float]] | None = None,
    supplementaires: list[tuple[float, float]] | None = None,
) -> tuple[Candidats, list[dict]]:
    """Renvoie (candidats, isolés). `isolés` = points existants/précédents inaccessibles dans ce scénario."""
    accessible = reseau.composante_principale(params)
    classe = reseau.classe_noeud()
    eligibles = np.flatnonzero(accessible & (classe <= CLASSE_MAX_CAMION)
                               & shapely.contains_xy(perimetre, reseau.lon, reseau.lat))
    c = perimetre.centroid
    proj = ProjectionLocale(c.x, c.y)
    x, y = proj.xy(reseau.lon[eligibles], reseau.lat[eligibles])
    pas = params.optimisation.espacement_candidats_m
    ix, iy = np.floor(x / pas), np.floor(y / pas)
    ecart = np.hypot(x - (ix + 0.5) * pas, y - (iy + 0.5) * pas)
    ordre = np.lexsort((ecart, classe[eligibles], iy, ix))
    cellules = np.column_stack((ix, iy))[ordre]
    premier = np.ones(len(ordre), dtype=bool)
    premier[1:] = (cellules[1:] != cellules[:-1]).any(axis=1)
    choisis = eligibles[ordre[premier]]

    noeuds = list(choisis)
    existant = [False] * len(noeuds)
    precedent = [False] * len(noeuds)
    noms = [f"C{i:04d}" for i in range(len(noeuds))]
    isoles: list[dict] = []

    def ajouter(lon: float, lat: float, nom: str, est_existant: bool, est_precedent: bool) -> None:
        idx_brut, _ = reseau.noeuds_proches([lon], [lat])
        if not accessible[idx_brut[0]]:
            isoles.append({"type": "point", "nom": nom, "lon": lon, "lat": lat,
                           "raison": "Isolé du réseau dans ce scénario (voies fermées ou impraticables)"})
            return
        n = int(idx_brut[0])
        if n in noeuds:
            k = noeuds.index(n)
            existant[k] |= est_existant
            precedent[k] |= est_precedent
            if est_existant:
                noms[k] = nom
            return
        noeuds.append(n)
        existant.append(est_existant)
        precedent.append(est_precedent)
        noms.append(nom)

    for s in params.points_regroupement.existants:
        ajouter(s.lon, s.lat, s.nom, True, False)
    for i, (lon, lat) in enumerate(precedents or []):
        ajouter(lon, lat, f"P{i:04d}", False, True)
    for i, (lon, lat) in enumerate(supplementaires or []):
        ajouter(lon, lat, f"IA{i:04d}", False, False)

    n_arr = np.asarray(noeuds, dtype=np.int64)
    return Candidats(n_arr, reseau.lon[n_arr], reseau.lat[n_arr], np.asarray(existant), np.asarray(precedent),
                     noms), isoles

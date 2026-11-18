"""Demande en déchets par maille (étiquetée `estimee`).

Répartition de la population (`population.total`, provisoire) entre mailles selon un indicateur
d'habitat, par ordre de préférence :
1. surface bâtie Google Open Buildings (data/snapshots/open_buildings_*.csv) ;
2. à défaut, longueur de voirie résidentielle OSM (« proxy_voirie ») — plus grossier, à remplacer.
Les quartiers ajoutés (événement jury) apportent leur propre population.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import Polygon

from app import config
from app.domain import Origine, Saison
from app.geo.reseau import CLASSES_HABITAT, Reseau
from app.geo.util import ProjectionLocale
from app.params.models import Parametres


@dataclass
class Demande:
    lon: np.ndarray
    lat: np.ndarray
    population: np.ndarray
    volume_m3_j: np.ndarray  # production totale
    volume_precollecte_m3_j: np.ndarray  # part des ménages abonnés → points de regroupement
    zone: np.ndarray  # nom d'arrondissement (ou du quartier ajouté)
    methode: str
    origine: str = Origine.ESTIMEE.value

    @property
    def n(self) -> int:
        return len(self.lon)

    def resume(self) -> dict:
        return {
            "methode": self.methode, "origine": self.origine, "mailles": self.n,
            "population": int(self.population.sum()),
            "volume_m3_j": round(float(self.volume_m3_j.sum()), 1),
            "volume_precollecte_m3_j": round(float(self.volume_precollecte_m3_j.sum()), 1),
        }


def _poids_open_buildings(proj: ProjectionLocale) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    fichiers = sorted(config.SNAPSHOTS_DIR.glob("open_buildings_*.csv"))
    if not fichiers:
        return None
    lon, lat, aire = [], [], []
    with fichiers[-1].open(encoding="utf-8") as f:
        for ligne in csv.DictReader(f):
            lon.append(float(ligne["lon"]))
            lat.append(float(ligne["lat"]))
            aire.append(float(ligne["aire_m2"]))
    x, y = proj.xy(lon, lat)
    return x, y, np.asarray(aire)


def _poids_voirie(reseau: Reseau, proj: ProjectionLocale) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    classe = reseau.classe if reseau.classe is not None else np.zeros(reseau.m, dtype=int)
    habitat = np.isin(classe, list(CLASSES_HABITAT))
    # Chaque voie à double sens apparaît deux fois : on ne garde que u < v (ou les sens uniques).
    garde = habitat & ((reseau.u < reseau.v) | ~_a_retour(reseau))
    mx = (reseau.lon[reseau.u[garde]] + reseau.lon[reseau.v[garde]]) / 2
    my = (reseau.lat[reseau.u[garde]] + reseau.lat[reseau.v[garde]]) / 2
    x, y = proj.xy(mx, my)
    return x, y, reseau.longueur_m[garde]


def _a_retour(r: Reseau) -> np.ndarray:
    cle = r.u.astype(np.int64) * r.n + r.v
    retour = r.v.astype(np.int64) * r.n + r.u
    return np.isin(retour, cle)


def estimer(
    params: Parametres, reseau: Reseau, perimetre, zones: dict, open_buildings: bool = True
) -> Demande:
    c = perimetre.centroid
    proj = ProjectionLocale(c.x, c.y)
    taille = params.optimisation.taille_maille_m

    source = _poids_open_buildings(proj) if open_buildings else None
    methode = "open_buildings" if source is not None else "proxy_voirie"
    x, y, w = source if source is not None else _poids_voirie(reseau, proj)

    ix, iy = np.floor(x / taille).astype(np.int64), np.floor(y / taille).astype(np.int64)
    cles, inverse = np.unique(np.column_stack((ix, iy)), axis=0, return_inverse=True)
    poids = np.bincount(inverse.ravel(), weights=w)
    cx, cy = (cles[:, 0] + 0.5) * taille, (cles[:, 1] + 0.5) * taille
    lon, lat = proj.lonlat(cx, cy)
    dedans = shapely.contains_xy(perimetre, lon, lat)
    lon, lat, poids = lon[dedans], lat[dedans], poids[dedans]
    population = params.population.total * poids / max(poids.sum(), 1e-9)

    noms = np.array(["?"] * len(lon), dtype=object)
    for f in zones["features"]:
        g = shapely.geometry.shape(f["geometry"])
        noms[shapely.contains_xy(g, lon, lat)] = f["properties"].get("nom")

    # Quartiers ajoutés : population répartie sur les mailles de leur polygone (ou leur centre).
    for q in params.quartiers_ajoutes:
        poly = Polygon(q.polygone)
        qx, qy = proj.xy(*np.asarray(poly.exterior.coords).T)
        gx = np.arange(np.floor(qx.min() / taille), np.ceil(qx.max() / taille)) + 0.5
        gy = np.arange(np.floor(qy.min() / taille), np.ceil(qy.max() / taille)) + 0.5
        mx, my = np.meshgrid(gx * taille, gy * taille)
        qlon, qlat = proj.lonlat(mx.ravel(), my.ravel())
        dans = shapely.contains_xy(poly, qlon, qlat)
        qlon, qlat = (qlon[dans], qlat[dans]) if dans.any() else (np.array([poly.centroid.x]),
                                                                  np.array([poly.centroid.y]))
        lon, lat = np.concatenate((lon, qlon)), np.concatenate((lat, qlat))
        population = np.concatenate((population, np.full(len(qlon), q.population / len(qlon))))
        noms = np.concatenate((noms, np.array([q.nom] * len(qlon), dtype=object)))

    kg = population * params.dechets.production_kg_hab_jour
    if params.reseau.saison == Saison.PLUIES:
        kg = kg * params.dechets.facteur_saison_pluies
    volume = kg / params.dechets.densite_kg_m3
    return Demande(lon, lat, population, volume, volume * params.abonnement.taux_initial, noms, methode)

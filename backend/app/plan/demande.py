"""Demande en déchets par maille (étiquetée `estimee`).

Répartition de la population (`population.total`, provisoire) entre mailles selon un indicateur
d'habitat, par ordre de préférence :
1. surface bâtie Google Open Buildings (data/snapshots/open_buildings_*.csv) ;
2. à défaut, longueur de voirie résidentielle OSM (« proxy_voirie ») — plus grossier, à remplacer.
Les quartiers ajoutés (événement jury) apportent leur propre population.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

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
    # Bâti par maille (Open Buildings ; zéros avec le proxy de voirie ou pour un quartier ajouté).
    nb_batiments: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.int64))
    surface_batie_m2: np.ndarray = field(default_factory=lambda: np.zeros(0))
    source_bati: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.lon)

    def resume(self) -> dict:
        r = {
            "methode": self.methode, "origine": self.origine, "mailles": self.n,
            "population": int(self.population.sum()),
            "volume_m3_j": round(float(self.volume_m3_j.sum()), 1),
            "volume_precollecte_m3_j": round(float(self.volume_precollecte_m3_j.sum()), 1),
        }
        if self.methode == "open_buildings":
            r["batiments"] = int(self.nb_batiments.sum())
            r["surface_batie_m2"] = round(float(self.surface_batie_m2.sum()))
            r["source_bati"] = self.source_bati
        return r


def instantane_open_buildings() -> Path | None:
    """Dernier instantané (préférence au .npz, plus rapide ; sinon le .csv)."""
    fichiers = sorted(config.SNAPSHOTS_DIR.glob("open_buildings_*.npz")) or sorted(
        config.SNAPSHOTS_DIR.glob("open_buildings_*.csv"))
    return fichiers[-1] if fichiers else None


@lru_cache(maxsize=2)
def _lire_open_buildings(chemin: str, mtime: float) -> dict[str, np.ndarray]:
    """Lecture mise en cache par (fichier, date de modification) : un recalcul ne relit pas le million de lignes."""
    p = Path(chemin)
    if p.suffix == ".npz":
        with np.load(p) as z:
            return {k: z[k] for k in ("lon", "lat", "aire_m2", "confiance")}
    lon, lat, aire, conf = [], [], [], []
    with p.open(encoding="utf-8") as f:
        for ligne in csv.DictReader(f):
            lon.append(float(ligne["lon"]))
            lat.append(float(ligne["lat"]))
            aire.append(float(ligne["aire_m2"]))
            conf.append(float(ligne.get("confiance") or 1.0))
    return {"lon": np.asarray(lon), "lat": np.asarray(lat), "aire_m2": np.asarray(aire, dtype=np.float32),
            "confiance": np.asarray(conf, dtype=np.float32)}


def batiments_open_buildings(params: Parametres) -> dict[str, np.ndarray] | None:
    """Bâtiments retenus (confiance ≥ seuil, aire ≥ minimum) avec leur poids plafonné."""
    chemin = instantane_open_buildings()
    if chemin is None:
        return None
    b = _lire_open_buildings(str(chemin), chemin.stat().st_mtime)
    d = params.demande
    garde = (b["confiance"] >= d.confiance_min) & (b["aire_m2"] >= d.aire_min_m2)
    aire = b["aire_m2"][garde].astype(np.float64)
    return {"lon": b["lon"][garde], "lat": b["lat"][garde], "aire_m2": aire,
            "poids": np.minimum(aire, d.aire_max_m2), "fichier": np.array(chemin.name)}


def _poids_open_buildings(params: Parametres, proj: ProjectionLocale):
    b = batiments_open_buildings(params)
    if b is None or len(b["poids"]) == 0:
        return None
    x, y = proj.xy(b["lon"], b["lat"])
    return x, y, b["poids"], b["aire_m2"]


@lru_cache(maxsize=8)
def _mailles_open_buildings(chemin: str, mtime: float, confiance_min: float, aire_min: float, aire_max: float,
                            lon0: float, lat0: float, taille: float):
    """Agrégation du bâti par maille, calculée une seule fois par jeu de réglages (1,7 M de bâtiments à Ouaga).

    Renvoie (ix, iy, poids, nb_batiments, surface) par maille occupée."""
    b = _lire_open_buildings(chemin, mtime)
    garde = (b["confiance"] >= confiance_min) & (b["aire_m2"] >= aire_min)
    aire = b["aire_m2"][garde].astype(np.float64)
    proj = ProjectionLocale(lon0, lat0)
    x, y = proj.xy(b["lon"][garde], b["lat"][garde])
    ix, iy = np.floor(x / taille).astype(np.int64), np.floor(y / taille).astype(np.int64)
    decal = 1 << 20  # clé entière unique (ix, iy) : bien plus rapide qu'un np.unique sur des lignes
    cle = (ix + decal) * (decal << 1) + (iy + decal)
    cles, inverse = np.unique(cle, return_inverse=True)
    poids = np.bincount(inverse, weights=np.minimum(aire, aire_max))
    nb = np.bincount(inverse)
    surf = np.bincount(inverse, weights=aire)
    return cles // (decal << 1) - decal, cles % (decal << 1) - decal, poids, nb, surf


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

    chemin = instantane_open_buildings() if (open_buildings and params.demande.open_buildings) else None
    agrege = None
    if chemin is not None:
        d = params.demande
        agrege = _mailles_open_buildings(str(chemin), chemin.stat().st_mtime, d.confiance_min, d.aire_min_m2,
                                         d.aire_max_m2, float(c.x), float(c.y), float(taille))
        if len(agrege[2]) == 0:
            agrege = None
    methode = "open_buildings" if agrege is not None else "proxy_voirie"
    if agrege is not None:
        kx, ky, poids, nb_bat, surf = agrege
    else:
        x, y, w = _poids_voirie(reseau, proj)
        ix, iy = np.floor(x / taille).astype(np.int64), np.floor(y / taille).astype(np.int64)
        cles, inverse = np.unique(np.column_stack((ix, iy)), axis=0, return_inverse=True)
        inverse = inverse.ravel()
        poids = np.bincount(inverse, weights=w)
        kx, ky = cles[:, 0], cles[:, 1]
        nb_bat, surf = np.zeros(len(cles), dtype=np.int64), np.zeros(len(cles))
    cx, cy = (kx + 0.5) * taille, (ky + 0.5) * taille
    lon, lat = proj.lonlat(cx, cy)
    dedans = shapely.contains_xy(perimetre, lon, lat)
    lon, lat, poids, nb_bat, surf = lon[dedans], lat[dedans], poids[dedans], nb_bat[dedans], surf[dedans]
    population = params.population.total * poids / max(poids.sum(), 1e-9)
    source_bati = {}
    if agrege is not None:
        source_bati = {"jeu": "Google Open Buildings v3", "fichier": chemin.name if chemin else None,
                       "confiance_min": params.demande.confiance_min,
                       "aire_m2": [params.demande.aire_min_m2, params.demande.aire_max_m2],
                       "licence": "CC BY 4.0 / ODbL 1.0"}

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
        nb_bat = np.concatenate((nb_bat, np.zeros(len(qlon), dtype=nb_bat.dtype)))
        surf = np.concatenate((surf, np.zeros(len(qlon))))

    kg = population * params.dechets.production_kg_hab_jour
    if params.reseau.saison == Saison.PLUIES:
        kg = kg * params.dechets.facteur_saison_pluies
    volume = kg / params.dechets.densite_kg_m3
    return Demande(lon, lat, population, volume, volume * params.abonnement.taux_initial, noms, methode,
                   nb_batiments=nb_bat, surface_batie_m2=surf, source_bati=source_bati)

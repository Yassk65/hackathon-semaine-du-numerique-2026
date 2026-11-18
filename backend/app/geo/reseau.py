"""Réseau routier local : graphe compact, saisons, fermetures, matrices de temps de parcours.

- Chargé depuis le dernier instantané `data/snapshots/routes_*.graphml` (fetch_osm.py),
  puis mis en cache en .npz (rechargement en quelques dizaines de ms).
- Les pénalités de saison et les fermetures sont appliquées AU GRAPHE avant chaque calcul :
  un tronçon fermé disparaît, une voie non revêtue coûte plus cher en saison des pluies.
- Le revêtement vient du tag OSM `surface` ; s'il manque, il est DÉDUIT du type de voie
  (étiqueté `estimee`) — à Ouagadougou, beaucoup de rues résidentielles ne sont pas bitumées.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

from app import config
from app.domain import Saison
from app.params.models import Parametres

REVETU, NON_REVETU = 0, 1
REVETEMENT_SOURCE_OSM, REVETEMENT_DEDUIT = 0, 1

SURFACES_REVETUES = {"paved", "asphalt", "concrete", "concrete:plates", "concrete:lanes", "paving_stones", "sett",
                     "chipseal", "metal", "wood"}
SURFACES_NON_REVETUES = {"unpaved", "ground", "dirt", "earth", "sand", "gravel", "fine_gravel", "compacted", "mud",
                         "grass", "pebblestone", "laterite", "rock", "woodchips"}
# Hypothèse de déduction quand `surface` est absent (à confirmer sur le terrain).
TYPES_PRESUMES_REVETUS = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link",
                          "primary_link", "secondary_link", "tertiary_link"}
# Vitesse relative par type de voie (× flotte.vitesse_moyenne_kmh).
FACTEUR_VITESSE = {"motorway": 1.6, "trunk": 1.5, "primary": 1.3, "secondary": 1.15, "tertiary": 1.0,
                   "unclassified": 0.85, "residential": 0.75, "living_street": 0.5, "service": 0.6, "track": 0.5,
                   "road": 0.75}
FACTEUR_NON_REVETU_SEC = 0.8  # même en saison sèche, une piste est plus lente
# Classe de voie (code entier, plus petit = plus importante).
CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "road",
           "living_street", "service", "track", "autre"]
CODE_CLASSE = {c: i for i, c in enumerate(CLASSES)}
CLASSES_HABITAT = {CODE_CLASSE[c] for c in ("residential", "living_street", "unclassified", "road")}
CLASSE_MAX_CAMION = CODE_CLASSE["road"]  # un point de regroupement doit être sur une voie ≤ « road »


def code_classe(highway) -> int:
    h = _premier(highway)
    if isinstance(h, str) and h.endswith("_link"):
        h = h[:-5]
    return CODE_CLASSE.get(h, CODE_CLASSE["autre"])


@dataclass
class Reseau:
    """Graphe orienté compact. Les nœuds sont indexés 0..n-1."""

    lon: np.ndarray  # (n,)
    lat: np.ndarray  # (n,)
    u: np.ndarray  # (m,) indices de départ
    v: np.ndarray  # (m,) indices d'arrivée
    longueur_m: np.ndarray  # (m,)
    facteur_vitesse: np.ndarray  # (m,)
    revetement: np.ndarray  # (m,) REVETU / NON_REVETU
    origine_revetement: np.ndarray  # (m,) REVETEMENT_SOURCE_OSM / REVETEMENT_DEDUIT
    way_id: np.ndarray  # (m,) identifiant de voie OSM (premier si plusieurs)
    classe: np.ndarray | None = None  # (m,) code de classe de voie (CLASSES)
    source: str = "inconnue"
    _cache: dict = field(default_factory=dict, repr=False)

    @property
    def n(self) -> int:
        return len(self.lon)

    @property
    def m(self) -> int:
        return len(self.u)

    # ------------------------------------------------------------------ coûts

    def temps_aretes_s(self, params: Parametres) -> np.ndarray:
        """Temps de parcours par arête (s) ; `inf` = arête fermée."""
        v_ms = params.flotte.vitesse_moyenne_kmh / 3.6 * self.facteur_vitesse
        non_rev = self.revetement == NON_REVETU
        v_ms = np.where(non_rev, v_ms * FACTEUR_NON_REVETU_SEC, v_ms)
        t = self.longueur_m / np.maximum(v_ms, 0.1)
        r = params.reseau
        if r.saison == Saison.PLUIES:
            t = t / (1 - r.baisse_vitesse_pluies)  # toutes les voies ralentissent
            t = np.where(non_rev, np.inf if r.fermer_non_revetu_pluies else t * r.penalite_non_revetu_pluies, t)
        if r.troncons_fermes:
            t = np.where(np.isin(self.way_id, np.asarray(r.troncons_fermes, dtype=np.int64)), np.inf, t)
        return t

    def cle_couts(self, params: Parametres) -> str:
        r = params.reseau
        brut = f"{self.source}|{params.flotte.vitesse_moyenne_kmh}|{r.saison}|{r.penalite_non_revetu_pluies}|" \
               f"{r.fermer_non_revetu_pluies}|{r.baisse_vitesse_pluies}|{sorted(r.troncons_fermes)}"
        return hashlib.sha1(brut.encode()).hexdigest()[:16]

    def matrice_creuse(self, params: Parametres) -> csr_matrix:
        cle = ("csr", self.cle_couts(params))
        if cle not in self._cache:
            t = self.temps_aretes_s(params)
            ok = np.isfinite(t)
            # Arêtes parallèles : csr additionnerait les doublons → on garde le minimum.
            ordre = np.lexsort((t[ok], self.v[ok], self.u[ok]))
            u, v, w = self.u[ok][ordre], self.v[ok][ordre], t[ok][ordre]
            premier = np.ones(len(u), dtype=bool)
            premier[1:] = (u[1:] != u[:-1]) | (v[1:] != v[:-1])
            self._cache[cle] = csr_matrix((np.maximum(w[premier], 1e-3), (u[premier], v[premier])),
                                          shape=(self.n, self.n))
        return self._cache[cle]

    # ------------------------------------------------------------------ accrochage

    @cached_property
    def _xy(self) -> np.ndarray:
        lat0 = math.radians(float(np.mean(self.lat)))
        return np.column_stack((self.lon * 111_320.0 * math.cos(lat0), self.lat * 110_574.0))

    @cached_property
    def _arbre(self) -> cKDTree:
        return cKDTree(self._xy)

    def _vers_xy(self, lon, lat) -> np.ndarray:
        lat0 = math.radians(float(np.mean(self.lat)))
        return np.column_stack((np.asarray(lon) * 111_320.0 * math.cos(lat0), np.asarray(lat) * 110_574.0))

    def composante_principale(self, params: Parametres) -> np.ndarray:
        """Masque des nœuds de la plus grande composante FORTEMENT connexe (aller ET retour possibles)."""
        cle = ("cfc", self.cle_couts(params))
        if cle not in self._cache:
            _, etiquettes = connected_components(self.matrice_creuse(params), directed=True, connection="strong")
            principale = np.bincount(etiquettes).argmax()
            self._cache[cle] = etiquettes == principale
        return self._cache[cle]

    def noeuds_proches(self, lon, lat, params: Parametres | None = None) -> tuple[np.ndarray, np.ndarray]:
        """Nœud le plus proche de chaque point (dans la composante principale si `params` est donné).

        Renvoie (indices, distances_m)."""
        pts = self._vers_xy(np.atleast_1d(lon), np.atleast_1d(lat))
        if params is None:
            d, i = self._arbre.query(pts)
            return i.astype(np.int64), d
        masque = self.composante_principale(params)
        sous = np.flatnonzero(masque)
        d, j = cKDTree(self._xy[sous]).query(pts)
        return sous[j].astype(np.int64), d

    # ------------------------------------------------------------------ matrices

    def temps_s(self, sources: np.ndarray, cibles: np.ndarray, params: Parametres) -> np.ndarray:
        """Matrice (len(sources) × len(cibles)) des temps de parcours en secondes (inf si inaccessible)."""
        sources = np.asarray(sources, dtype=np.int64)
        uniques, inverse = np.unique(sources, return_inverse=True)
        lignes = dijkstra(self.matrice_creuse(params), directed=True, indices=uniques)
        return lignes[np.ix_(inverse, np.asarray(cibles, dtype=np.int64))]

    def distances_m(self, sources: np.ndarray, cibles: np.ndarray, params: Parametres) -> np.ndarray:
        """Longueurs (m) des itinéraires les plus RAPIDES (pour les coûts au km)."""
        g = self.matrice_creuse(params)
        sources = np.asarray(sources, dtype=np.int64)
        cibles = np.asarray(cibles, dtype=np.int64)
        uniques, inverse = np.unique(sources, return_inverse=True)
        temps, pred = dijkstra(g, directed=True, indices=uniques, return_predecessors=True)
        # Longueur de l'arête (pred[x] → x), la plus rapide si arêtes parallèles.
        t = self.temps_aretes_s(params)
        ok = np.isfinite(t)
        ordre = np.lexsort((t[ok], self.v[ok], self.u[ok]))
        u, v, lg = self.u[ok][ordre], self.v[ok][ordre], self.longueur_m[ok][ordre]
        premier = np.ones(len(u), dtype=bool)
        premier[1:] = (u[1:] != u[:-1]) | (v[1:] != v[:-1])
        longueur = csr_matrix((lg[premier], (u[premier], v[premier])), shape=(self.n, self.n))
        out = np.empty((len(uniques), len(cibles)))
        for a in range(len(uniques)):
            p = pred[a].astype(np.int64)
            a_parent = p >= 0
            el = np.zeros(self.n)
            el[a_parent] = np.asarray(longueur[p[a_parent], np.flatnonzero(a_parent)]).ravel()
            # Saut de pointeurs (Wyllie) : somme des longueurs jusqu'à la racine en O(n log profondeur).
            somme, anc = el, p.copy()
            while (anc >= 0).any():
                v_ = anc >= 0
                somme = somme.copy()
                somme[v_] += somme[anc[v_]]
                nouv = anc.copy()
                nouv[v_] = anc[anc[v_]]
                anc = nouv
            out[a] = np.where(np.isfinite(temps[a, cibles]), somme[cibles], np.inf)
        return out[inverse]

    # ------------------------------------------------------------------ chemins

    def classe_noeud(self) -> np.ndarray:
        """Meilleure (plus petite) classe de voie touchant chaque nœud."""
        if "classe_noeud" not in self._cache:
            c = self.classe if self.classe is not None else np.full(self.m, CODE_CLASSE["residential"])
            out = np.full(self.n, CODE_CLASSE["autre"], dtype=np.int64)
            np.minimum.at(out, self.u, c)
            np.minimum.at(out, self.v, c)
            self._cache["classe_noeud"] = out
        return self._cache["classe_noeud"]

    def arc_le_plus_rapide(self, params: Parametres) -> dict[tuple[int, int], int]:
        """(u, v) → indice de l'arc ouvert le plus rapide entre u et v."""
        cle = ("arcs", self.cle_couts(params))
        if cle not in self._cache:
            t = self.temps_aretes_s(params)
            ok = np.flatnonzero(np.isfinite(t))
            ordre = ok[np.argsort(t[ok], kind="stable")[::-1]]  # le plus rapide écrit en dernier
            self._cache[cle] = {(int(self.u[k]), int(self.v[k])): int(k) for k in ordre}
        return self._cache[cle]

    def chemins(self, paires: list[tuple[int, int]], params: Parametres, lot: int = 64) -> dict[tuple[int, int], list[int]]:
        """Suite de nœuds du trajet le plus rapide pour chaque paire (source, cible) ; [] si inaccessible."""
        g = self.matrice_creuse(params)
        par_source: dict[int, list[int]] = {}
        for s_, c in paires:
            par_source.setdefault(int(s_), []).append(int(c))
        sources = list(par_source)
        out: dict[tuple[int, int], list[int]] = {}
        for i in range(0, len(sources), lot):
            bloc = sources[i:i + lot]
            temps, pred = dijkstra(g, directed=True, indices=bloc, return_predecessors=True)
            for a, s_ in enumerate(bloc):
                for c in par_source[s_]:
                    if not np.isfinite(temps[a, c]):
                        out[(s_, c)] = []
                        continue
                    noeuds, x = [c], c
                    while x != s_:
                        x = int(pred[a, x])
                        noeuds.append(x)
                    out[(s_, c)] = noeuds[::-1]
        return out

    # ------------------------------------------------------------------ tronçons (événements « route fermée »)

    @cached_property
    def _arbre_aretes(self) -> cKDTree:
        xy = self._xy
        return cKDTree((xy[self.u] + xy[self.v]) / 2)

    def troncon_proche(self, lon: float, lat: float, distance_max_m: float = 150.0) -> dict | None:
        """Voie OSM la plus proche d'un clic : identifiant, distance, géométrie complète de la voie."""
        p = self._vers_xy([lon], [lat])[0]
        k = min(40, self.m)
        _, candidats = self._arbre_aretes.query(p, k=k)
        meilleur, d_min = None, math.inf
        xy = self._xy
        for e in np.atleast_1d(candidats):
            a, b = xy[self.u[e]], xy[self.v[e]]
            ab = b - a
            t = float(np.clip(np.dot(p - a, ab) / max(float(np.dot(ab, ab)), 1e-9), 0, 1))
            d = float(np.linalg.norm(p - (a + t * ab)))
            if d < d_min:
                meilleur, d_min = int(e), d
        if meilleur is None or d_min > distance_max_m:
            return None
        return {**self.troncon(int(self.way_id[meilleur])), "distance_m": round(d_min, 1)}

    def troncon(self, way_id: int) -> dict:
        arcs = np.flatnonzero(self.way_id == way_id)
        vus, lignes, longueur = set(), [], 0.0
        for e in arcs:
            cle = (min(self.u[e], self.v[e]), max(self.u[e], self.v[e]))
            if cle in vus:
                continue
            vus.add(cle)
            longueur += float(self.longueur_m[e])
            lignes.append([[round(float(self.lon[n]), 6), round(float(self.lat[n]), 6)] for n in (self.u[e], self.v[e])])
        e0 = int(arcs[0]) if len(arcs) else None
        return {
            "way_id": int(way_id),
            "longueur_m": round(longueur),
            "revetu": bool(e0 is not None and self.revetement[e0] == REVETU),
            "revetement_deduit": bool(e0 is not None and self.origine_revetement[e0] == REVETEMENT_DEDUIT),
            "classe": CLASSES[int(self.classe[e0])] if e0 is not None and self.classe is not None else None,
            "geometrie": {"type": "MultiLineString", "coordinates": lignes},
        }

    # ------------------------------------------------------------------ résumé

    def resume(self) -> dict:
        # Une voie à double sens = deux arcs : on compte chaque paire de nœuds une seule fois.
        a, b = np.minimum(self.u, self.v), np.maximum(self.u, self.v)
        _, uniques = np.unique(a.astype(np.int64) * self.n + b, return_index=True)
        lg = self.longueur_m[uniques]
        non_rev = self.revetement[uniques] == NON_REVETU
        deduit = self.origine_revetement[uniques] == REVETEMENT_DEDUIT
        km = lg.sum() / 1000
        return {
            "source": self.source, "noeuds": self.n, "arcs": self.m, "km_voies": round(float(km), 1),
            "part_non_revetue": round(float(lg[non_rev].sum() / 1000 / max(km, 1e-9)), 3),
            "part_revetement_deduit": round(float(lg[deduit].sum() / 1000 / max(km, 1e-9)), 3),
        }


# ---------------------------------------------------------------------- chargement


def _premier(x):
    if isinstance(x, list):
        return x[0] if x else None
    if isinstance(x, str) and x.startswith("[") and x.endswith("]"):  # graphml : listes sérialisées
        contenu = [s.strip(" '\"") for s in x[1:-1].split(",") if s.strip()]
        return contenu[0] if contenu else None
    return x


def classer_revetement(surface, highway) -> tuple[int, int]:
    s = _premier(surface)
    if isinstance(s, str):
        s = s.lower()
        if s in SURFACES_REVETUES:
            return REVETU, REVETEMENT_SOURCE_OSM
        if s in SURFACES_NON_REVETUES:
            return NON_REVETU, REVETEMENT_SOURCE_OSM
    h = _premier(highway)
    return (REVETU if h in TYPES_PRESUMES_REVETUS else NON_REVETU), REVETEMENT_DEDUIT


def dernier_instantane(dossier: Path | None = None) -> Path | None:
    dossier = dossier or config.SNAPSHOTS_DIR
    fichiers = sorted(dossier.glob("routes_*.graphml"))
    return fichiers[-1] if fichiers else None


def depuis_graphml(chemin: Path) -> Reseau:
    import osmnx as ox

    g = ox.load_graphml(chemin)
    ids = list(g.nodes)
    index = {nid: i for i, nid in enumerate(ids)}
    lon = np.array([g.nodes[n]["x"] for n in ids], dtype=float)
    lat = np.array([g.nodes[n]["y"] for n in ids], dtype=float)
    u, v, lg, fv, rv, orv, way, cl = [], [], [], [], [], [], [], []
    for a, b, d in g.edges(data=True):
        u.append(index[a])
        v.append(index[b])
        lg.append(float(d.get("length", 0.0)) or 1.0)
        h = _premier(d.get("highway"))
        fv.append(FACTEUR_VITESSE.get(h, 0.75))
        r, o = classer_revetement(d.get("surface"), d.get("highway"))
        rv.append(r)
        orv.append(o)
        w = _premier(d.get("osmid"))
        way.append(int(w) if w is not None else -1)
        cl.append(code_classe(d.get("highway")))
    return Reseau(lon, lat, np.array(u), np.array(v), np.array(lg), np.array(fv), np.array(rv, dtype=np.int8),
                  np.array(orv, dtype=np.int8), np.array(way, dtype=np.int64), np.array(cl, dtype=np.int8),
                  source=chemin.name)


def charger(chemin: Path | None = None) -> Reseau:
    """Dernier instantané, via le cache .npz s'il est à jour."""
    chemin = chemin or dernier_instantane()
    if chemin is None:
        raise FileNotFoundError("Aucun instantané routes_*.graphml : lancer data/prepare/fetch_osm.py")
    cache = config.CACHE_DIR / f"reseau_v2_{chemin.stem}.npz"
    if cache.exists() and cache.stat().st_mtime >= chemin.stat().st_mtime:
        z = np.load(cache)
        return Reseau(**{k: z[k] for k in z.files if k != "source"}, source=str(z["source"]))
    r = depuis_graphml(chemin)
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, lon=r.lon, lat=r.lat, u=r.u, v=r.v, longueur_m=r.longueur_m,
                        facteur_vitesse=r.facteur_vitesse, revetement=r.revetement,
                        origine_revetement=r.origine_revetement, way_id=r.way_id, classe=r.classe,
                        source=np.array(r.source))
    return r

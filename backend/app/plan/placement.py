"""Placement des points de regroupement : p-médiane avec capacités et portée maximale.

Par arrondissement (résolus en parallèle) :
    min  Σ vol_i · d_ij · x_ij  +  P_ns · Σ vol_i · (1 − Σ_j x_ij)  +  P_chg · Σ_{j nouveau} y_j
    s.c. Σ_j x_ij ≤ 1 ;  x_ij ≤ y_j ;  Σ_i vol_i x_ij ≤ cap · y_j ;  Σ_j y_j ≤ K_zone
         x_ij n'existe que si d_ij ≤ portée des charrettes.
Deux algorithmes, au choix (`optimisation.algorithme`) :
- « graphes » (défaut) : d_ij = plus court chemin sur le graphe routier (Dijkstra borné à la portée), puis
  p-médiane capacitée par glouton d'ajout + substitution de sommets de Teitz & Bart (voir `plan/graphes.py`) ;
- « ortools » : CP-SAT avec limite de temps, d_ij = distance à vol d'oiseau × facteur de détour.
Les deux sont amorcés par une heuristique gloutonne qui sert aussi de REPLI.
"""

from __future__ import annotations

import math
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
from ortools.sat.python import cp_model
from scipy.spatial import cKDTree

from app.geo.util import ProjectionLocale
from app.params.models import Parametres
from app.plan.candidats import Candidats
from app.plan.demande import Demande

ECHELLE_L = 1000  # m³ → litres (entiers pour CP-SAT)
# Sous ce budget par zone, CP-SAT n'a pas le temps de faire mieux que le glouton (construire le modèle coûte
# déjà plusieurs secondes) : on garde le glouton. CP-SAT s'active avec un budget plus large (optimisation.duree_max_s).
BUDGET_MIN_CPSAT_S = 2.0


@dataclass
class ResultatZone:
    zone: str
    solveur: str  # "cp-sat-optimal" | "cp-sat" | "glouton"
    ouverts: list[int]
    affectation: dict[int, int]  # maille → candidat
    k: int
    duree_s: float


@dataclass
class Placement:
    ouverts: np.ndarray  # indices de candidats ouverts
    affectation: np.ndarray  # (n_mailles,) indice de candidat ou -1
    distance_m: np.ndarray  # (n_mailles,) distance maille → point (inf si non servie)
    zones: list[ResultatZone] = field(default_factory=list)


def _repartir_k(volumes: dict[str, float], k_total: int, cap: float) -> dict[str, int]:
    """Répartit K points entre zones au prorata du volume, SANS jamais dépasser K au total.

    Chaque zone non vide reçoit au moins un point tant qu'il en reste (les plus gros volumes d'abord)."""
    total = sum(volumes.values()) or 1.0
    brut = {z: k_total * v / total for z, v in volumes.items()}
    k = {z: math.floor(b) for z, b in brut.items()}
    for z in sorted(volumes, key=volumes.get, reverse=True):
        if k[z] == 0 and volumes[z] > 0 and sum(k.values()) < k_total:
            k[z] = 1
    while sum(k.values()) > k_total:
        z = max(k, key=lambda x: (k[x], -volumes[x]))
        k[z] -= 1
    reste = k_total - sum(k.values())
    for z in sorted(brut, key=lambda z: brut[z] - math.floor(brut[z]), reverse=True):
        if reste <= 0:
            break
        if volumes[z] > 0:
            k[z] += 1
            reste -= 1
    return k


def _glouton(vol: np.ndarray, paires: list[tuple[int, int, float]], cands: list[int], cap: float, k: int,
             precedent: set[int], imposes: set[int] | None = None) -> tuple[list[int], dict[int, int]]:
    """Ouvre d'abord les points imposés (existants ou ajoutés par l'opérateur), puis successivement le
    candidat qui sert le plus de volume (préférence aux précédents)."""
    imposes = imposes or set()
    par_cand: dict[int, list[tuple[float, int]]] = {j: [] for j in cands}
    for i, j, d in paires:
        par_cand[j].append((d, i))
    for lst in par_cand.values():
        lst.sort()
    libre = set(range(len(vol)))
    ouverts: list[int] = []
    affect: dict[int, int] = {}

    def servir(j: int) -> list[int]:
        reste, servis = cap, []
        for _d, i in par_cand[j]:
            if i in libre and vol[i] <= reste:
                reste -= vol[i]
                servis.append(i)
        return servis

    for j in sorted(imposes):
        ouverts.append(j)
        for i in servir(j):
            affect[i] = j
            libre.discard(i)
    for _ in range(max(0, k - len(ouverts))):
        meilleur, gain_max, servis_max = None, 0.0, []
        for j in cands:
            if j in ouverts:
                continue
            servis = servir(j)
            gain = float(sum(vol[i] for i in servis))
            gain *= 1.05 if j in precedent else 1.0
            if gain > gain_max:
                meilleur, gain_max, servis_max = j, gain, servis
        if meilleur is None:
            break
        ouverts.append(meilleur)
        for i in servis_max:
            affect[i] = meilleur
            libre.discard(i)
    return ouverts, affect


def _resoudre_zone(nom: str, vol: np.ndarray, paires: list[tuple[int, int, float]], cands: list[int], cap: float,
                   k: int, precedent: set[int], params: Parametres, duree_max: float,
                   imposes: set[int] | None = None) -> ResultatZone:
    import time

    t0 = time.perf_counter()
    imposes = imposes or set()
    k = max(k, len(imposes))
    ouverts_g, affect_g = _glouton(vol, paires, cands, cap, k, precedent, imposes)
    if duree_max < BUDGET_MIN_CPSAT_S or not paires:
        return ResultatZone(nom, "glouton", ouverts_g, affect_g, k, time.perf_counter() - t0)
    # CP-SAT seulement là où il peut changer quelque chose : une demande atteignable reste non servie.
    atteignables = {i for i, _, _ in paires}
    if all(i in affect_g for i in atteignables):
        return ResultatZone(nom, "glouton (tout servi)", ouverts_g, affect_g, k, time.perf_counter() - t0)

    o = params.optimisation
    vol_l = np.rint(vol * ECHELLE_L).astype(np.int64)
    cap_l = int(cap * ECHELLE_L)
    m = cp_model.CpModel()
    y = {j: m.NewBoolVar(f"y{j}") for j in cands}
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    par_maille: dict[int, list] = {}
    par_cand: dict[int, list] = {j: [] for j in cands}
    cout = []
    for i, j, d in paires:
        v = m.NewBoolVar(f"x{i}_{j}")
        x[(i, j)] = v
        m.AddImplication(v, y[j])
        par_maille.setdefault(i, []).append(v)
        par_cand[j].append((i, v))
        cout.append(int(vol_l[i]) * round(d) * v)
    servi = {}
    for i, vs in par_maille.items():
        m.Add(sum(vs) <= 1)
        servi[i] = sum(vs)
    for j, lst in par_cand.items():
        if lst:
            m.Add(sum(int(vol_l[i]) * v for i, v in lst) <= cap_l * y[j])
        elif j not in imposes:
            m.Add(y[j] == 0)
        if j in imposes:
            m.Add(y[j] == 1)  # point existant ou ajouté par l'opérateur : toujours ouvert
    m.Add(sum(y.values()) <= k)
    p_ns = int(o.penalite_non_servi_m)
    cout += [p_ns * int(vol_l[i]) * (1 - s) for i, s in servi.items()]
    if precedent:
        p_chg = int(o.penalite_changement * vol_l.sum() / max(k, 1))
        cout += [p_chg * y[j] for j in cands if j not in precedent]
    m.Minimize(sum(cout))
    for j in cands:
        m.AddHint(y[j], j in ouverts_g)
    for (i, j), v in x.items():
        m.AddHint(v, affect_g.get(i) == j)

    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = duree_max
    s.parameters.num_workers = 1
    s.parameters.random_seed = params.meta.graine
    statut = s.Solve(m)
    if statut not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return ResultatZone(nom, "glouton", ouverts_g, affect_g, k, time.perf_counter() - t0)
    ouverts = [j for j in cands if s.Value(y[j])]
    affect = {i: j for (i, j), v in x.items() if s.Value(v)}
    return ResultatZone(nom, "cp-sat-optimal" if statut == cp_model.OPTIMAL else "cp-sat", ouverts, affect, k,
                        time.perf_counter() - t0)


def _resoudre_zone_graphe(nom: str, vol: np.ndarray, paires: list[tuple[int, int, float]], cands: list[int],
                          cap: float, k: int, precedent: set[int], params: Parametres, duree_max: float,
                          imposes: set[int]) -> ResultatZone:
    """p-médiane sur le graphe : glouton d'ajout (amorce) puis substitution de sommets de Teitz & Bart."""
    import time

    from app.plan.graphes import p_mediane

    t0 = time.perf_counter()
    k = max(k, len(imposes))
    ouverts_g, affect_g = _glouton(vol, paires, cands, cap, k, precedent, imposes)
    if not paires:
        return ResultatZone(nom, "graphes (glouton)", ouverts_g, affect_g, k, time.perf_counter() - t0)
    o = params.optimisation
    p_chg = o.penalite_changement * float(vol.sum()) / max(k, 1) if precedent else 0.0
    ouverts, affect, solveur = p_mediane(vol, paires, cands, cap, k, precedent, imposes, o.penalite_non_servi_m,
                                         p_chg, max(duree_max, 0.3), initiaux=ouverts_g)
    # Garde-fou : on ne rend jamais moins de volume servi que l'amorce gloutonne.
    if sum(vol[i] for i in affect) + 1e-9 < sum(vol[i] for i in affect_g):
        return ResultatZone(nom, "graphes (glouton)", ouverts_g, affect_g, k, time.perf_counter() - t0)
    return ResultatZone(nom, solveur, ouverts, affect, k, time.perf_counter() - t0)


def placer(params: Parametres, demande: Demande, cands: Candidats, duree_max_s: float | None = None,
           reseau=None) -> Placement:
    o, pr = params.optimisation, params.points_regroupement
    cap = pr.capacite_m3 / params.frequences.vidage_points_jours  # m³/jour qu'un point peut absorber
    portee = params.precollecte.distance_max_km * 1000 / o.facteur_detour_precollecte
    duree = o.duree_max_s if duree_max_s is None else duree_max_s
    par_graphe = o.algorithme == "graphes" and reseau is not None and cands.n > 0
    if par_graphe:
        from app.plan.graphes import paires_reseau

        # Distances RÉSEAU (Dijkstra sur le graphe des charrettes), portée réelle sans facteur de détour.
        paires_g, _ = paires_reseau(reseau, cands.noeud, demande.lon, demande.lat,
                                    params.precollecte.distance_max_km * 1000)
        par_maille_g: dict[int, list[tuple[int, float]]] = {}
        for i, j, d in paires_g:
            par_maille_g.setdefault(i, []).append((j, d))

    c = (float(np.mean(cands.lon)), float(np.mean(cands.lat))) if cands.n else (0.0, 0.0)
    proj = ProjectionLocale(*c)
    mx, my = proj.xy(demande.lon, demande.lat)
    cx, cy = proj.xy(cands.lon, cands.lat)
    vol = demande.volume_precollecte_m3_j

    # Chaque candidat appartient à la zone de la maille la plus proche (cohérent avec le découpage).
    arbre_m = cKDTree(np.column_stack((mx, my)))
    _, plus_proche = arbre_m.query(np.column_stack((cx, cy)))
    zone_cand = demande.zone[plus_proche] if demande.n else np.array([], dtype=object)

    arbre_c = cKDTree(np.column_stack((cx, cy)))
    voisins = arbre_c.query_ball_point(np.column_stack((mx, my)), r=portee)

    zones = sorted({str(z) for z in demande.zone})
    volumes = {z: float(vol[demande.zone == z].sum()) for z in zones}
    k_zone = _repartir_k(volumes, pr.nb_max, cap)

    taches = []
    for z in zones:
        mailles = np.flatnonzero(demande.zone == z)
        locaux = {int(i): a for a, i in enumerate(mailles)}
        cand_z = [int(j) for j in np.flatnonzero(zone_cand == z)]
        cand_set = set(cand_z)
        paires = []
        for i in mailles:
            if par_graphe:  # distance sur le graphe routier
                paires.extend((locaux[int(i)], j, d) for j, d in par_maille_g.get(int(i), []) if j in cand_set)
                continue
            for j in voisins[i]:
                if j in cand_set:
                    d = math.hypot(mx[i] - cx[j], my[i] - cy[j]) * o.facteur_detour_precollecte
                    paires.append((locaux[int(i)], j, d))
        prec = {j for j in cand_z if cands.precedent[j] or cands.existant[j]}
        imposes = {j for j in cand_z if cands.existant[j]}
        taches.append((z, mailles, vol[mailles], paires, cand_z, prec, imposes))

    workers = max(1, min(len(taches), os.cpu_count() or 2)) if o.paralleliser else 1
    # Budget de temps TOTAL respecté : chaque vague de zones parallèles reçoit une part égale
    # (moins une marge pour construire les modèles).
    vagues = math.ceil(len(taches) / workers) if taches else 1
    duree_zone = max(0.0, duree * 0.8 / vagues) if duree > 0 else 0.0

    def lancer(t):
        z, mailles, v, paires, cand_z, prec, imposes = t
        if par_graphe:
            return mailles, _resoudre_zone_graphe(z, v, paires, cand_z, cap, k_zone[z], prec, params, duree_zone,
                                                  imposes)
        return mailles, _resoudre_zone(z, v, paires, cand_z, cap, k_zone[z], prec, params, duree_zone, imposes)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        resultats = list(ex.map(lancer, taches))

    affectation = np.full(demande.n, -1, dtype=np.int64)
    ouverts: list[int] = []
    for mailles, r in resultats:
        ouverts += r.ouverts
        for a, j in r.affectation.items():
            affectation[mailles[a]] = j
    dist = np.full(demande.n, np.inf)
    ok = affectation >= 0
    dist[ok] = np.hypot(mx[ok] - cx[affectation[ok]], my[ok] - cy[affectation[ok]]) * o.facteur_detour_precollecte
    if par_graphe:  # distance réelle sur le graphe pour les mailles servies
        for i in np.flatnonzero(ok):
            dist[i] = next((d for j, d in par_maille_g.get(int(i), []) if j == affectation[i]), dist[i])
    return Placement(np.asarray(sorted(set(ouverts)), dtype=np.int64), affectation, dist, [r for _, r in resultats])

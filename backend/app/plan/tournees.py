"""Tournées des camions (une journée) : tournées avec capacités, vidages à la décharge, temps de travail.

- Seuls les camions DISPONIBLES (nombre − en_panne) existent dans le modèle : un camion en panne
  ne peut jamais être affecté.
- Chaque camion part du garage, charge aux points (et aux dépotoirs confirmés), vide à la décharge
  autant de fois que nécessaire (copies « vidage » de la décharge) et rentre VIDE au garage.
- Temps de parcours = graphe routier du scénario (pluies, fermetures) + temps de service.
- Solveur : OR-Tools Routing (recherche locale guidée, temps limité). Repli : glouton
  « plus proche voisin + vidage quand plein ».
- Les visites impossibles (flotte, temps) sont abandonnées AVEC une raison, jamais en silence.
"""

from __future__ import annotations

import itertools
import math
import time
from dataclasses import dataclass, field

import numpy as np
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from app.geo.reseau import Reseau
from app.params.models import Parametres

DEPOT, VISITE, VIDAGE, FIN = "depot", "visite", "vidage", "fin"
PENALITE_POINT = 10**9  # FCFA fictifs : abandonner un point coûte bien plus que n'importe quel trajet
PENALITE_DEPOTOIR = 5 * 10**8


@dataclass
class Visite:
    id: str
    type: str  # "point" | "depotoir"
    lon: float
    lat: float
    charge_t: float


@dataclass
class Site:
    nature: str  # DEPOT / VISITE / VIDAGE
    noeud: int
    lon: float
    lat: float
    charge_kg: int = 0
    visite: Visite | None = None
    nom: str = ""


@dataclass
class Camion:
    id: str
    type: str
    capacite_t: float
    cout_km_fcfa: float
    cout_jour_fcfa: float


@dataclass
class Tournee:
    camion: Camion
    arrets: list[dict]
    noeuds: list[int]  # nœuds réseau successifs des arrêts (pour la géométrie)
    duree_h: float
    charge_t: float
    voyages: int
    km: float = 0.0
    cout_fcfa: float = 0.0
    geometrie: list[list[float]] = field(default_factory=list)
    arcs: list[int] = field(default_factory=list)  # indices des arcs du réseau empruntés


@dataclass
class ResultatJour:
    jour: int
    solveur: str
    tournees: list[Tournee]
    abandonnees: list[dict]
    duree_s: float


def camions_disponibles(params: Parametres) -> list[Camion]:
    out = []
    for t in params.flotte.types:
        for k in range(t.disponibles):
            out.append(Camion(f"{t.type}-{k + 1:02d}", t.type, t.capacite_t, t.cout_km_fcfa, t.cout_jour_fcfa))
    return out


def _sites(params: Parametres, reseau: Reseau, visites: list[Visite], camions: list[Camion]) -> list[Site]:
    cap_min = min(c.capacite_t for c in camions)
    f = params.flotte
    brut: list[Site] = [Site(DEPOT, -1, f.depot.lon, f.depot.lat, nom=f.depot.nom)]
    for v in visites:
        # Une visite plus lourde qu'un camion est découpée en chargements PLEINS + un reste.
        reste = v.charge_t
        while reste > 1e-6:
            morceau = min(reste, cap_min)
            brut.append(Site(VISITE, -1, v.lon, v.lat, round(morceau * 1000), v, v.id))
            reste -= morceau
    total_t = sum(v.charge_t for v in visites)
    copies = min(400, math.ceil(total_t / cap_min) + len(camions))
    for d in f.decharges:
        for _ in range(max(1, copies // len(f.decharges))):
            brut.append(Site(VIDAGE, -1, d.lon, d.lat, nom=d.nom))
    # Fin de journée : chaque camion termine par un vidage à la décharge (puis rentre au garage).
    d0 = f.decharges[0]
    for _ in camions:
        brut.append(Site(FIN, -1, d0.lon, d0.lat, nom=d0.nom))
    noeuds, _ = reseau.noeuds_proches([s.lon for s in brut], [s.lat for s in brut], params)
    for s, n in zip(brut, noeuds, strict=True):
        s.noeud = int(n)
    return brut


def _matrice(sites: list[Site], reseau: Reseau, params: Parametres) -> np.ndarray:
    """Temps entiers (s) — la MÊME matrice sert au glouton et à OR-Tools (pas d'écart d'arrondi)."""
    uniques, inverse = np.unique([s.noeud for s in sites], return_inverse=True)
    t = reseau.temps_s(uniques, uniques, params)[np.ix_(inverse, inverse)]
    return np.where(np.isfinite(t), np.rint(t), 10**7).astype(np.int64)


def _service_s(s: Site, params: Parametres) -> int:
    if s.nature == VISITE:
        return int(params.flotte.duree_service_point_min * 60)
    if s.nature in (VIDAGE, FIN):
        return int(params.flotte.duree_dechargement_min * 60)
    return 0


def _ortools(sites, camions, temps, params: Parametres, duree_max: float, initiales=None):
    n, nv = len(sites), len(camions)
    fins = [i for i, s in enumerate(sites) if s.nature == FIN]
    manager = pywrapcp.RoutingIndexManager(n, nv, [0] * nv, fins)
    routing = pywrapcp.RoutingModel(manager)
    t_int = temps
    service = [_service_s(s, params) for s in sites]
    v_ms = params.flotte.vitesse_moyenne_kmh / 3.6

    def temps_cb(a, b):
        i, j = manager.IndexToNode(a), manager.IndexToNode(b)
        return int(t_int[i, j] + service[i])

    t_idx = routing.RegisterTransitCallback(temps_cb)
    horizon = int(params.flotte.heures_service * 3600)
    routing.AddDimension(t_idx, 0, horizon, True, "temps")
    temps_dim = routing.GetDimensionOrDie("temps")
    retour = int(service[fins[0]] + t_int[fins[0], 0])  # vidage final + retour garage
    for v in range(nv):
        temps_dim.CumulVar(routing.End(v)).SetMax(max(0, horizon - retour))

    # Coût (FCFA) ≈ temps × coût kilométrique × vitesse moyenne, + coût fixe journalier par camion utilisé.
    couts_par_type: dict[float, int] = {}
    for v, c in enumerate(camions):
        if c.cout_km_fcfa not in couts_par_type:
            k = c.cout_km_fcfa * v_ms / 1000

            def cout_cb(a, b, k=k):
                i, j = manager.IndexToNode(a), manager.IndexToNode(b)
                return int(t_int[i, j] * k)

            couts_par_type[c.cout_km_fcfa] = routing.RegisterTransitCallback(cout_cb)
        routing.SetArcCostEvaluatorOfVehicle(couts_par_type[c.cout_km_fcfa], v)
        routing.SetFixedCostOfVehicle(int(c.cout_jour_fcfa), v)

    # Charge (kg) : + à chaque visite ; au vidage, −(plus grande capacité) compensé par une marge (slack)
    # qui ramène la charge à 0. Ce transit est le MÊME pour tous les camions : des transits négatifs
    # dépendant du véhicule empêchent OR-Tools de relire une solution initiale (flotte mixte 8 t / 10 t).
    caps = [int(c.capacite_t * 1000) for c in camions]
    cap_max = max(caps)

    def charge_cb(a):
        s = sites[manager.IndexToNode(a)]
        return s.charge_kg if s.nature == VISITE else (-cap_max if s.nature == VIDAGE else 0)

    routing.AddDimensionWithVehicleCapacity(routing.RegisterUnaryTransitCallback(charge_cb), cap_max, caps, True,
                                            "charge")
    charge = routing.GetDimensionOrDie("charge")
    for node, s in enumerate(sites):
        if node == 0 or s.nature == FIN:
            continue
        idx = manager.NodeToIndex(node)
        if s.nature != VIDAGE:
            charge.SlackVar(idx).SetValue(0)
        penalite = 0 if s.nature == VIDAGE else (PENALITE_POINT if s.visite.type == "point" else PENALITE_DEPOTOIR)
        routing.AddDisjunction([idx], penalite)

    p = pywrapcp.DefaultRoutingSearchParameters()
    p.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    p.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    p.time_limit.FromMilliseconds(int(max(duree_max, 0.5) * 1000))
    sol = None
    if initiales is not None:
        # Démarrage à chaud depuis la solution gloutonne (garantit une première solution réalisable).
        routing.CloseModelWithParameters(p)
        depart = routing.ReadAssignmentFromRoutes(
            [[manager.NodeToIndex(nd) for nd, _ in seq if nd != 0 and sites[nd].nature != FIN] for seq in initiales],
            True)
        if depart is not None:
            sol = routing.SolveFromAssignmentWithParameters(depart, p)
        else:
            import logging

            logging.getLogger(__name__).warning("Solution gloutonne refusée par OR-Tools (contraintes incohérentes ?)")
    if sol is None:
        sol = routing.SolveWithParameters(p)
    if sol is None:
        return None
    routes = []
    for v in range(nv):
        idx = routing.Start(v)
        seq = []
        while not routing.IsEnd(idx):
            seq.append((manager.IndexToNode(idx), sol.Value(temps_dim.CumulVar(idx))))
            idx = sol.Value(routing.NextVar(idx))
        fin = sol.Value(temps_dim.CumulVar(idx))
        if len(seq) > 1:  # camion utilisé : vidage final puis retour au garage
            seq.append((manager.IndexToNode(idx), fin))
            seq.append((0, fin + retour))
        else:
            seq.append((0, 0))
        routes.append(seq)
    return routes


def _glouton(sites, camions, temps, params: Parametres):
    """Plus proche voisin, vidage à la décharge quand plus rien ne rentre, vidage final puis garage."""
    from collections import deque

    horizon = params.flotte.heures_service * 3600
    svc = [_service_s(s, params) for s in sites]
    a_faire = {i for i, s in enumerate(sites) if s.nature == VISITE}
    pool = deque(i for i, s in enumerate(sites) if s.nature == VIDAGE)
    fins = [i for i, s in enumerate(sites) if s.nature == FIN]
    routes = []
    for v, c in enumerate(camions):
        cap, f = c.capacite_t * 1000, fins[v]
        cur, t, charge, seq = 0, 0.0, 0.0, [(0, 0)]

        def finissable(depuis, t_dep, j, f=f):
            return t_dep + temps[depuis, j] + svc[j] + temps[j, f] + svc[f] + temps[f, 0] <= horizon

        while a_faire:
            choix = min((j for j in a_faire if charge + sites[j].charge_kg <= cap and finissable(cur, t + svc[cur], j)),
                        key=lambda j: temps[cur, j], default=None)
            if choix is not None:
                t += svc[cur] + temps[cur, choix]
                seq.append((choix, int(t)))
                charge += sites[choix].charge_kg
                cur = choix
                a_faire.discard(choix)
                continue
            if charge > 0 and pool:
                k = pool[0]
                t_k = t + svc[cur] + temps[cur, k]
                if any(sites[j].charge_kg <= cap and finissable(k, t_k + svc[k], j) for j in a_faire):
                    pool.popleft()
                    t, cur, charge = t_k, k, 0.0
                    seq.append((k, int(t)))
                    continue
            break
        if len(seq) > 1:
            t += svc[cur] + temps[cur, f]
            seq.append((f, int(t)))
            t += svc[f] + temps[f, 0]
            seq.append((0, int(t)))
        else:
            seq.append((0, 0))
        routes.append(seq)
    return routes


def planifier_jour(
    jour: int, visites: list[Visite], params: Parametres, reseau: Reseau, duree_max_s: float
) -> ResultatJour:
    t0 = time.perf_counter()
    camions = camions_disponibles(params)
    if not camions:
        return ResultatJour(jour, "aucun", [], [{**_vis(v), "raison": "Aucun camion disponible"} for v in visites], 0.0)
    if not visites:
        return ResultatJour(jour, "aucun", [], [], 0.0)
    sites = _sites(params, reseau, visites, camions)
    temps = _matrice(sites, reseau, params)  # Dijkstra sur le graphe des camions (saison, routes barrées)
    routes = _glouton(sites, camions, temps, params)
    solveur = "glouton"
    if params.optimisation.algorithme == "graphes":
        from app.plan.graphes import tournees_graphes

        svc = [_service_s(s, params) for s in sites]
        par_graphe = tournees_graphes(sites, camions, temps, params, svc,
                                      {"visite": VISITE, "vidage": VIDAGE, "fin": FIN})
        # On garde la meilleure des deux : d'abord le tonnage servi, puis le temps total roulé.
        def bilan(rs):
            servi = sum(sites[n].charge_kg for r in rs for n, _ in r if sites[n].nature == VISITE)
            return (servi, -sum(r[-1][1] for r in rs))

        if bilan(par_graphe) >= bilan(routes):
            routes, solveur = par_graphe, "graphes (Clarke-Wright + 2-opt + Or-opt)"
        return _resultat(jour, solveur, sites, camions, routes, visites, t0)
    if duree_max_s > 0:
        ameliorees = _ortools(sites, camions, temps, params, duree_max_s, initiales=routes)
        if ameliorees is not None:
            routes, solveur = ameliorees, "or-tools"
    return _resultat(jour, solveur, sites, camions, routes, visites, t0)


def _resultat(jour: int, solveur: str, sites: list[Site], camions: list[Camion], routes, visites: list[Visite],
              t0: float) -> ResultatJour:
    tournees: list[Tournee] = []
    servis: dict[str, float] = {}
    for c, seq in zip(camions, routes, strict=True):
        if len(seq) <= 2:
            continue
        arrets, noeuds, charge_t, voyages, charge_bord = [], [], 0.0, 0, 0.0
        for node, t in seq:
            s = sites[node]
            noeuds.append(s.noeud)
            nature = VIDAGE if s.nature == FIN else s.nature
            a = {"type": nature if s.nature != VISITE else s.visite.type, "nom": s.nom, "lon": s.lon,
                 "lat": s.lat, "arrivee_min": round(t / 60, 1)}
            if s.nature == VISITE:
                a["charge_t"] = round(s.charge_kg / 1000, 2)
                charge_t += s.charge_kg / 1000
                charge_bord += s.charge_kg / 1000
                servis[s.visite.id] = servis.get(s.visite.id, 0.0) + s.charge_kg / 1000
                a["charge_bord_t"] = round(charge_bord, 2)
            elif s.nature in (VIDAGE, FIN):
                voyages += 1
                charge_bord = 0.0
            arrets.append(a)
        # Fusion des vidages consécutifs (copies inutiles) et des arrêts identiques successifs.
        propres, nds = [], []
        for a, nd in zip(arrets, noeuds, strict=True):
            if propres and a["type"] == "vidage" and propres[-1]["type"] == "vidage":
                voyages -= 1
                continue
            propres.append(a)
            nds.append(nd)
        tournees.append(Tournee(c, propres, nds, round(seq[-1][1] / 3600, 2), round(charge_t, 2), voyages))

    abandonnees = []
    for v in visites:
        manque = v.charge_t - servis.get(v.id, 0.0)
        if manque > 0.01:  # tolérance d'arrondi (chargements découpés au kg)
            abandonnees.append({**_vis(v), "charge_non_collectee_t": round(manque, 2),
                                "raison": "Flotte disponible insuffisante (capacité ou temps de travail)"})
    return ResultatJour(jour, solveur, tournees, abandonnees, time.perf_counter() - t0)


def _vis(v: Visite) -> dict:
    return {"type": v.type, "id": v.id, "lon": v.lon, "lat": v.lat, "charge_t": round(v.charge_t, 2)}


def completer_geometrie(jours: list[ResultatJour], reseau: Reseau, params: Parametres) -> None:
    """Ajoute à chaque tournée sa géométrie (suite de [lon, lat]), ses km et son coût."""
    paires = {(a, b) for r in jours for t in r.tournees for a, b in zip(t.noeuds, t.noeuds[1:], strict=False)
              if a != b}
    chemins = reseau.chemins(sorted(paires), params)
    arcs = reseau.arc_le_plus_rapide(params)
    for r in jours:
        for t in r.tournees:
            geo, metres, utilises = [], 0.0, []
            for a, b in zip(t.noeuds, t.noeuds[1:], strict=False):
                ch = chemins.get((a, b), [a]) if a != b else [a]
                for x, y in itertools.pairwise(ch):
                    k = arcs[(x, y)]
                    utilises.append(k)
                    metres += float(reseau.longueur_m[k])
                pts = [[round(float(reseau.lon[k]), 6), round(float(reseau.lat[k]), 6)] for k in ch]
                geo.extend(pts if not geo else pts[1:])
            t.geometrie = geo
            t.arcs = utilises
            t.km = round(metres / 1000, 1)
            t.cout_fcfa = round(t.km * t.camion.cout_km_fcfa + t.camion.cout_jour_fcfa)

"""Optimisation par la théorie des graphes (algorithmes explicites, sans solveur boîte noire).

Le réseau routier OSM est un graphe G = (V, E) : V = carrefours (≈ 84 000 à Ouagadougou), E = tronçons.
- Graphe des CHARRETTES (pré-collecte) : non orienté, poids = longueur (m) ; on y marche dans les deux sens.
- Graphe des CAMIONS : orienté (sens uniques), poids = temps de parcours (s) selon la saison et les routes
  barrées (`Reseau.matrice_creuse`).

1. **Plus courts chemins — Dijkstra** (tas binaire, O(|E| log |V|)), en multi-sources et à rayon borné
   (`limit`) : distance RÉSEAU de chaque maille de demande à chaque emplacement candidat (≤ portée des
   charrettes), et matrice des temps entre les arrêts des camions.
2. **Placement des points — p-médiane capacitée sur le graphe** : glouton d'ajout (on ouvre le sommet qui
   réduit le plus la distance totale pondérée par le volume) puis **substitution de sommets de Teitz & Bart**
   (on échange un point ouvert contre un sommet voisin tant que le coût baisse), avec capacité des points,
   points imposés et pénalité de changement (stabilité du plan).
3. **Tournées — algorithme des économies de Clarke & Wright** autour de la décharge (le CTVD est le « hub »
   de chaque voyage), puis amélioration locale **2-opt** (inversion de segments) et **Or-opt** (déplacement de
   1 à 3 arrêts consécutifs), enfin affectation des voyages aux camions par **« first-fit decreasing »**
   (bin packing sur la durée de travail).
4. **Connexité** : les sommets hors de la composante fortement connexe principale (routes barrées, pluies)
   sont exclus et listés comme isolés (`Reseau.composante_principale`).
"""

from __future__ import annotations

import hashlib
import time
from collections import OrderedDict

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

ALGORITHME_GRAPHES = "graphes"
PASSES_TEITZ_BART = 2  # passes complètes de substitution de sommets (2 : meilleur compromis qualité / < 30 s)
PASSES_RELOCATE = 4  # passes de déplacement d'arrêts entre voyages
GARDE_FOU_S = 25.0  # jamais atteint en pratique : protège la démo d'un cas pathologique

# ---------------------------------------------------------------------------------------------- distances


def graphe_charrettes(reseau) -> csr_matrix:
    """Graphe NON orienté pondéré par la longueur (m) : une charrette circule dans les deux sens."""
    if "charrettes" not in reseau._cache:
        u, v, w = reseau.u, reseau.v, np.maximum(reseau.longueur_m, 0.1)
        a, b = np.minimum(u, v), np.maximum(u, v)
        ordre = np.lexsort((w, b, a))
        a, b, w = a[ordre], b[ordre], w[ordre]
        premier = np.ones(len(a), dtype=bool)
        premier[1:] = (a[1:] != a[:-1]) | (b[1:] != b[:-1])  # arêtes parallèles : la plus courte
        reseau._cache["charrettes"] = csr_matrix((w[premier], (a[premier], b[premier])), shape=(reseau.n, reseau.n))
    return reseau._cache["charrettes"]


_LIGNES: OrderedDict = OrderedDict()  # (contexte, sommet candidat) → (mailles atteintes, distances)


def paires_reseau(reseau, noeuds_cand: np.ndarray, lon_m: np.ndarray, lat_m: np.ndarray, portee_m: float,
                  lot: int = 64) -> tuple[list[tuple[int, int, float]], np.ndarray]:
    """Couples (maille i, candidat j, distance réseau en m) avec distance ≤ portée.

    Dijkstra multi-sources depuis les candidats, borné à la portée (`limit`) : seuls les sommets voisins sont
    explorés. La distance d'une maille = accès au carrefour le plus proche + chemin sur le graphe.
    Le résultat de chaque SOMMET est mis en cache : un recalcul (panne, pluie, quartier) ne relance Dijkstra
    que pour les nouveaux candidats."""
    noeuds_m, acces = reseau.noeuds_proches(lon_m, lat_m)
    contexte = hashlib.sha1(noeuds_m.tobytes() + acces.astype(np.float32).tobytes()
                            + np.float64(portee_m).tobytes() + reseau.source.encode()).hexdigest()
    noeuds_cand = np.asarray(noeuds_cand, dtype=np.int64)
    manquants = np.unique([n for n in noeuds_cand.tolist() if (contexte, n) not in _LIGNES])
    if len(manquants):
        g = graphe_charrettes(reseau)
        for debut in range(0, len(manquants), lot):
            bloc = manquants[debut:debut + lot]
            d = dijkstra(g, directed=False, indices=bloc, limit=portee_m)[:, noeuds_m] + acces[None, :]
            for a, n in enumerate(bloc.tolist()):
                ii = np.flatnonzero(d[a] <= portee_m)
                _LIGNES[(contexte, n)] = (ii, d[a, ii])
        while len(_LIGNES) > 60000:
            _LIGNES.popitem(last=False)
    paires: list[tuple[int, int, float]] = []
    for j, n in enumerate(noeuds_cand.tolist()):
        ii, dd = _LIGNES[(contexte, n)]
        paires.extend(zip(ii.tolist(), [j] * len(ii), dd.tolist(), strict=True))
    return paires, acces


# ------------------------------------------------------------------------- p-médiane (Teitz & Bart)


def _cout(ouverts: np.ndarray, pi: np.ndarray, pj: np.ndarray, pd: np.ndarray, vol: np.ndarray, cap: float,
          p_ns: float, p_chg: float, precedent_mask: np.ndarray) -> float:
    """Coût vectorisé d'un ensemble de sommets ouverts : chaque maille va au point ouvert le PLUS PROCHE
    sur le graphe ; volume sans point à portée ou au-delà de la capacité d'un point = non servi (pénalisé)."""
    sel = ouverts[pj]
    meilleur = np.full(len(vol), np.inf)
    np.minimum.at(meilleur, pi[sel], pd[sel])
    servi = np.isfinite(meilleur)
    cout = float((vol[servi] * meilleur[servi]).sum()) + p_ns * float(vol[~servi].sum())
    # Charge des points (affectation au plus proche) : le dépassement de capacité compte comme non servi.
    idx = np.flatnonzero(sel)
    ordre = idx[np.argsort(pd[idx], kind="stable")]
    _, premiers = np.unique(pi[ordre], return_index=True)  # plus proche point ouvert de chaque maille
    k = ordre[premiers]
    charge = np.bincount(pj[k], weights=vol[pi[k]], minlength=len(ouverts))
    cout += p_ns * float(np.maximum(charge - cap, 0).sum())
    cout += p_chg * float((ouverts & ~precedent_mask).sum())
    return cout


def p_mediane(vol: np.ndarray, paires: list[tuple[int, int, float]], cands: list[int], cap: float, k: int,
              precedent: set[int], imposes: set[int], p_ns: float, p_chg: float, duree_max: float,
              initiaux: list[int] | None = None) -> tuple[list[int], dict[int, int], str]:
    """p-médiane capacitée : glouton d'ajout + substitution de sommets (Teitz & Bart), temps limité."""
    t0 = time.perf_counter()
    if not paires:
        return sorted(imposes), {}, "graphes (aucun couple à portée)"
    loc = {j: a for a, j in enumerate(cands)}
    pi = np.fromiter((p[0] for p in paires), dtype=np.int64, count=len(paires))
    pj = np.fromiter((loc[p[1]] for p in paires), dtype=np.int64, count=len(paires))
    pd = np.fromiter((p[2] for p in paires), dtype=np.float64, count=len(paires))
    nc = len(cands)
    prec = np.zeros(nc, dtype=bool)
    prec[[loc[j] for j in precedent if j in loc]] = True
    ouverts = np.zeros(nc, dtype=bool)
    ouverts[[loc[j] for j in imposes if j in loc]] = True
    k = max(k, int(ouverts.sum()))
    utiles = np.unique(pj)  # sommets qui atteignent au moins une maille
    if initiaux:  # construction déjà faite (glouton d'ajout sur le volume servi)
        ouverts[[loc[j] for j in initiaux if j in loc]] = True
    cout = _cout(ouverts, pi, pj, pd, vol, cap, p_ns, p_chg, prec)

    # 1) Glouton d'ajout : à chaque étape, le sommet qui fait le plus baisser le coût.
    while ouverts.sum() < k and not initiaux and time.perf_counter() - t0 < GARDE_FOU_S:
        meilleur, gain = -1, 0.0
        for j in utiles:
            if ouverts[j]:
                continue
            ouverts[j] = True
            c = _cout(ouverts, pi, pj, pd, vol, cap, p_ns, p_chg, prec)
            ouverts[j] = False
            if cout - c > gain:
                meilleur, gain = j, cout - c
        if meilleur < 0:
            break
        ouverts[meilleur] = True
        cout -= gain

    # 2) Substitution de sommets (Teitz & Bart) : échanger un point ouvert (non imposé) contre un sommet
    #    qui dessert les mêmes mailles, tant que le coût baisse.
    impose_mask = np.zeros(nc, dtype=bool)
    impose_mask[[loc[j] for j in imposes if j in loc]] = True
    voisins: dict[int, np.ndarray] = {}
    ameliore, passes = True, 0
    # Nombre de passes FIXE (et non une durée) : même entrée ⇒ même plan. La durée n'est qu'un garde-fou.
    while ameliore and passes < PASSES_TEITZ_BART and time.perf_counter() - t0 < GARDE_FOU_S:
        ameliore, passes = False, passes + 1
        for j in np.flatnonzero(ouverts & ~impose_mask):
            if j not in voisins:
                mailles = np.unique(pi[pj == j])
                voisins[j] = np.unique(pj[np.isin(pi, mailles)])
            for jp in voisins[j]:
                if ouverts[jp]:
                    continue
                ouverts[j], ouverts[jp] = False, True
                c = _cout(ouverts, pi, pj, pd, vol, cap, p_ns, p_chg, prec)
                if c < cout - 1e-6:
                    cout, ameliore = c, True
                    break
                ouverts[j], ouverts[jp] = True, False
            if time.perf_counter() - t0 > GARDE_FOU_S:
                break

    # Affectation finale capacitée : couples par distance croissante, dans la limite de capacité.
    reste = {j: cap for j in np.flatnonzero(ouverts)}
    affect: dict[int, int] = {}
    for a in np.argsort(pd, kind="stable"):
        i, j = int(pi[a]), int(pj[a])
        if i in affect or j not in reste or vol[i] > reste[j] + 1e-9:
            continue
        affect[i] = cands[j]
        reste[j] -= vol[i]
    return [cands[j] for j in np.flatnonzero(ouverts)], affect, "graphes (p-médiane Teitz-Bart)"


# ----------------------------------------------------------------- tournées (Clarke & Wright + 2-opt)


def _duree_voyage(seq: list[int], depuis: int, hub: int, temps: np.ndarray, svc: list[int]) -> float:
    t, cur = 0.0, depuis
    for x in seq:
        t += svc[cur] + temps[cur, x]
        cur = x
    return t + svc[cur] + temps[cur, hub] + svc[hub]


def _deux_opt(seq: list[int], hub: int, temps: np.ndarray, svc: list[int]) -> list[int]:
    """2-opt orienté : inverser un segment tant que la durée du voyage hub → … → hub diminue."""
    meilleur = _duree_voyage(seq, hub, hub, temps, svc)
    ameliore = True
    while ameliore:
        ameliore = False
        for a in range(len(seq) - 1):
            for b in range(a + 1, len(seq)):
                essai = seq[:a] + seq[a:b + 1][::-1] + seq[b + 1:]
                d = _duree_voyage(essai, hub, hub, temps, svc)
                if d < meilleur - 1e-6:
                    seq, meilleur, ameliore = essai, d, True
    return seq


def _or_opt(seq: list[int], hub: int, temps: np.ndarray, svc: list[int]) -> list[int]:
    """Or-opt : déplacer un bloc de 1 à 3 arrêts consécutifs à une meilleure position."""
    meilleur = _duree_voyage(seq, hub, hub, temps, svc)
    ameliore = True
    while ameliore:
        ameliore = False
        for longueur in (1, 2, 3):
            for a in range(len(seq) - longueur + 1):
                bloc, reste = seq[a:a + longueur], seq[:a] + seq[a + longueur:]
                for p in range(len(reste) + 1):
                    if p == a:
                        continue
                    essai = reste[:p] + bloc + reste[p:]
                    d = _duree_voyage(essai, hub, hub, temps, svc)
                    if d < meilleur - 1e-6:
                        seq, meilleur, ameliore = essai, d, True
                        break
                if ameliore:
                    break
            if ameliore:
                break
    return seq


def clarke_wright(visites: list[int], charges: list[float], cap: float, hub: int, temps: np.ndarray,
                  svc: list[int], horizon: float, cap_lourd: float | None = None, lourds_max: int = 0
                  ) -> list[list[int]]:
    """Économies de Clarke & Wright autour du hub (décharge) : fusionner deux voyages i…|…j quand
    s(i, j) = t(i, hub) + t(hub, j) − t(i, j) est le plus grand, sous capacité et durée de travail.

    Flotte mixte : au plus `lourds_max` voyages peuvent dépasser `cap` jusqu'à `cap_lourd` (ils seront confiés
    aux grands camions), ce qui évite des allers-retours inutiles au CTVD."""
    route_de = {v: [v] for v in visites}
    charge_de = {v: c for v, c in zip(visites, charges, strict=True)}
    lourds = 0
    cap_lourd = cap_lourd or cap
    economies = []
    for i in visites:
        for j in visites:
            if i != j:
                economies.append((temps[i, hub] + temps[hub, j] - temps[i, j], i, j))
    economies.sort(reverse=True)
    for s, i, j in economies:
        if s <= 0:
            break
        ri, rj = route_de[i], route_de[j]
        if ri is rj or ri[-1] != i or rj[0] != j:
            continue
        ci, cj = charge_de[ri[0]], charge_de[rj[0]]
        total = ci + cj
        lourd_avant = (ci > cap + 1e-9) + (cj > cap + 1e-9)
        if total > cap_lourd + 1e-9:
            continue
        if total > cap + 1e-9 and lourd_avant == 0 and lourds >= lourds_max:
            continue  # plus de place pour un voyage lourd
        fusion = ri + rj
        if _duree_voyage(fusion, hub, hub, temps, svc) > horizon:
            continue
        for x in fusion:
            route_de[x] = fusion
        charge_de[fusion[0]] = total
        lourds += (total > cap + 1e-9) - lourd_avant
    voyages, vus = [], set()
    for v in visites:
        r = route_de[v]
        if id(r) not in vus:
            vus.add(id(r))
            voyages.append(r)
    charge = dict(zip(visites, charges, strict=True))
    voyages = _relocate(voyages, charge, cap, hub, temps, svc, horizon, cap_lourd)
    return [_or_opt(_deux_opt(r, hub, temps, svc), hub, temps, svc) for r in voyages if r]


def _relocate(voyages: list[list[int]], charge: dict[int, float], cap: float, hub: int, temps: np.ndarray,
              svc: list[int], horizon: float, cap_lourd: float | None = None) -> list[list[int]]:
    """Recherche locale ENTRE voyages : déplacer un arrêt vers la meilleure position d'un autre voyage
    (capacité respectée) tant que la durée totale baisse ; un voyage vidé disparaît (un aller-retour
    au CTVD de moins)."""
    t0 = time.perf_counter()
    voyages = [list(r) for r in voyages]
    charges = [sum(charge[x] for x in r) for r in voyages]
    duree = [_duree_voyage(r, hub, hub, temps, svc) for r in voyages]
    ameliore, passes = True, 0
    while ameliore and passes < PASSES_RELOCATE and time.perf_counter() - t0 < GARDE_FOU_S:
        ameliore, passes = False, passes + 1
        for a in range(len(voyages)):
            for x in list(voyages[a]):
                sans = [y for y in voyages[a] if y != x]
                d_sans = _duree_voyage(sans, hub, hub, temps, svc) if sans else 0.0
                gain_retrait = duree[a] - d_sans
                meilleur = None
                for b in range(len(voyages)):
                    # Un voyage ne devient pas « lourd » par déplacement (le nombre de voyages lourds est fixé).
                    limite = cap_lourd if (cap_lourd and charges[b] > cap + 1e-9) else cap
                    if b == a or not voyages[b] or charges[b] + charge[x] > limite + 1e-9:
                        continue
                    for p in range(len(voyages[b]) + 1):
                        essai = voyages[b][:p] + [x] + voyages[b][p:]
                        d = _duree_voyage(essai, hub, hub, temps, svc)
                        if d > horizon:
                            continue
                        delta = d - duree[b] - gain_retrait
                        if delta < -1e-6 and (meilleur is None or delta < meilleur[0]):
                            meilleur = (delta, b, essai, d)
                if meilleur:
                    _, b, essai, d = meilleur
                    voyages[a], duree[a], charges[a] = sans, d_sans, charges[a] - charge[x]
                    voyages[b], duree[b], charges[b] = essai, d, charges[b] + charge[x]
                    ameliore = True
            if time.perf_counter() - t0 > GARDE_FOU_S:
                break
    return [r for r in voyages if r]


def tournees_graphes(sites, camions, temps: np.ndarray, params, svc: list[int], natures: dict) -> list:
    """Voyages de Clarke-Wright (+2-opt, Or-opt), puis affectation aux camions par first-fit decreasing.

    Renvoie, pour chaque camion, la séquence [(indice de site, arrivée en s)] au format du planificateur."""
    VISITE, VIDAGE, FIN = natures["visite"], natures["vidage"], natures["fin"]
    horizon = params.flotte.heures_service * 3600
    visites = [i for i, s in enumerate(sites) if s.nature == VISITE]
    vidages = [i for i, s in enumerate(sites) if s.nature == VIDAGE]
    fins = [i for i, s in enumerate(sites) if s.nature == FIN]
    if not visites or not vidages:
        return [[(0, 0), (0, 0)] for _ in camions]
    hub = vidages[0]
    cap = min(c.capacite_t for c in camions) * 1000  # un voyage « normal » tient dans n'importe quel camion
    cap_lourd = max(c.capacite_t for c in camions) * 1000
    grands = [v for v, c in enumerate(camions) if c.capacite_t * 1000 > cap + 1e-9]
    # Voyages lourds possibles ≈ grands camions × voyages qu'un camion fait dans sa journée.
    aller_retour = float(np.median([temps[hub, i] + temps[i, hub] for i in visites])) + 3 * svc[visites[0]] + svc[hub]
    lourds_max = len(grands) * max(1, int(horizon // max(aller_retour, 1.0)) - 1)
    charges = [sites[i].charge_kg for i in visites]
    voyages = clarke_wright(visites, charges, cap, hub, temps, svc, horizon, cap_lourd, lourds_max)
    charge_v = {i: c for i, c in zip(visites, charges, strict=True)}
    lourd = {id(r): sum(charge_v[x] for x in r) > cap + 1e-9 for r in voyages}
    # Bin packing (first-fit decreasing) : voyages lourds d'abord (réservés aux grands camions), puis les plus
    # longs, dans le premier camion déjà utilisé qui peut encore le faire (moins de coûts fixes).
    voyages.sort(key=lambda r: (not lourd[id(r)], -_duree_voyage(r, hub, hub, temps, svc)))
    etat = [{"pos": 0, "t": 0.0, "voyages": []} for _ in camions]
    for r in voyages:
        ordre = sorted(range(len(camions)), key=lambda v: (not etat[v]["voyages"], etat[v]["t"]))
        for v in ordre:
            if lourd[id(r)] and v not in grands:
                continue
            e = etat[v]
            fin_voyage = e["t"] + _duree_voyage(r, e["pos"], hub, temps, svc)
            if fin_voyage + temps[hub, 0] <= horizon:
                e["voyages"].append(r)
                e["t"], e["pos"] = fin_voyage, hub
                break
    routes, pool = [], list(vidages[1:]) + [hub]
    for v, e in enumerate(etat):
        if not e["voyages"]:
            routes.append([(0, 0), (0, 0)])
            continue
        seq, cur, t = [(0, 0)], 0, 0.0
        for n, r in enumerate(e["voyages"]):
            for x in r:
                t += svc[cur] + temps[cur, x]
                seq.append((x, int(t)))
                cur = x
            dernier = n == len(e["voyages"]) - 1
            cible = fins[v] if dernier else (pool.pop() if pool else hub)
            t += svc[cur] + temps[cur, cible]
            seq.append((cible, int(t)))
            cur = cible
        t += svc[cur] + temps[cur, 0]
        seq.append((0, int(t)))
        routes.append(seq)
    return routes

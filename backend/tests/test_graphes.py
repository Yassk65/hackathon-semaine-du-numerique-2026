"""Optimisation par la théorie des graphes : Dijkstra, p-médiane (Teitz-Bart), Clarke-Wright + 2-opt + Or-opt."""

import numpy as np
import pytest

from app.plan import graphes
from tests.test_plan import LAT0, LON0, PAS, _ctrl, _plan, flotte, grille, params


@pytest.fixture(scope="module")
def reseau():
    return grille()


def test_distances_reseau_respectent_le_graphe(reseau):
    """Distance réseau ≥ distance à vol d'oiseau, et ≤ portée."""
    cand = np.array([0, 13, 70])  # sommets de la grille
    lon = np.array([LON0 + 2 * PAS, LON0 + 5 * PAS])
    lat = np.array([LAT0 + 1 * PAS, LAT0 + 6 * PAS])
    paires, _ = graphes.paires_reseau(reseau, cand, lon, lat, 2000)
    assert paires
    for i, j, d in paires:
        dx = (lon[i] - reseau.lon[cand[j]]) * 111320 * np.cos(np.radians(LAT0))
        dy = (lat[i] - reseau.lat[cand[j]]) * 110574
        assert d >= np.hypot(dx, dy) - 1.0 and d <= 2000


def test_clarke_wright_capacite_et_completude():
    rng = np.random.default_rng(1)
    pts = rng.uniform(0, 5000, size=(25, 2))
    hub = 25
    tous = np.vstack([pts, [[2500, 2500]]])
    temps = np.rint(np.hypot(*(tous[:, None, :] - tous[None, :, :]).transpose(2, 0, 1)) / 8).astype(np.int64)
    svc = [600] * 25 + [1200]
    visites, charges = list(range(25)), [1500.0] * 25
    voyages = graphes.clarke_wright(visites, charges, 8000, hub, temps, svc, 8 * 3600)
    assert sorted(x for r in voyages for x in r) == visites  # chaque arrêt exactement une fois
    assert all(sum(charges[x] for x in r) <= 8000 for r in voyages)  # capacité
    assert len(voyages) < 25  # les économies ont bien fusionné des voyages


def test_deux_opt_ne_degrade_jamais():
    rng = np.random.default_rng(2)
    pts = rng.uniform(0, 3000, size=(9, 2))
    temps = np.rint(np.hypot(*(pts[:, None, :] - pts[None, :, :]).transpose(2, 0, 1))).astype(np.int64)
    svc = [0] * 9
    seq = [1, 5, 2, 7, 3, 8, 4, 6]
    avant = graphes._duree_voyage(seq, 0, 0, temps, svc)
    apres = graphes._duree_voyage(graphes._or_opt(graphes._deux_opt(seq, 0, temps, svc), 0, temps, svc), 0, 0, temps, svc)
    assert apres <= avant and sorted(seq) == sorted(graphes._deux_opt(seq, 0, temps, svc))


def test_p_mediane_points_imposes_et_capacite():
    vol = np.array([5.0, 5.0, 5.0, 5.0])
    paires = [(0, 10, 100.0), (1, 10, 200.0), (2, 11, 100.0), (3, 12, 50.0), (3, 11, 300.0)]
    ouverts, affect, _ = graphes.p_mediane(vol, paires, [10, 11, 12], cap=10.0, k=2, precedent=set(), imposes={12},
                                           p_ns=50000, p_chg=0, duree_max=1)
    assert 12 in ouverts and len(ouverts) <= 2
    charge = {}
    for i, j in affect.items():
        charge[j] = charge.get(j, 0) + vol[i]
    assert all(c <= 10.0 for c in charge.values())


def test_plan_complet_par_les_graphes(reseau):
    plan = _plan(reseau, params(optimisation={"algorithme": "graphes", "duree_max_s": 3}))
    assert any("graphes" in s for s in plan["solveurs"]["placement"])
    assert any("graphes" in s or s == "glouton" for s in plan["solveurs"]["tournees"])
    c = _ctrl(plan)
    for nom in ("Capacité des points respectée", "Capacité des camions respectée", "Aucun camion en panne affecté",
                "Durée de travail respectée"):
        assert c[nom], nom
    # Déterminisme : même entrée ⇒ même plan.
    plan2 = _plan(reseau, params(optimisation={"algorithme": "graphes", "duree_max_s": 3}))
    assert [p["id"] for p in plan["points"]] == [p["id"] for p in plan2["points"]]
    assert plan["indicateurs"]["km_j"] == plan2["indicateurs"]["km_j"]


def test_graphes_et_camions_en_panne(reseau):
    plan = _plan(reseau, params(optimisation={"algorithme": "graphes"},
                                flotte=flotte(benne=3, panne_benne=3, ampli=1, panne_ampli=0)))
    assert {t["camion"] for j in plan["jours"] for t in j["tournees"]} <= {"ampliroll-01"}

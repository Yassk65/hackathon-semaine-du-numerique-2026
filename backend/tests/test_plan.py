"""Planificateur de bout en bout sur un petit quartier fictif (grille au centre de Ouaga, sans OSM)."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import db
from app.geo.reseau import CODE_CLASSE, NON_REVETU, REVETU, Reseau
from app.main import create_app
from app.params.loader import charger
from app.plan import calcul

N, PAS, LON0, LAT0 = 12, 0.002, -1.535, 12.355  # 12×12 nœuds espacés d'environ 220 m


def grille() -> Reseau:
    """Lignes horizontales j % 4 == 0 : tertiaires revêtues ; tout le reste : résidentiel non revêtu."""
    idx = lambda i, j: i * N + j
    lon = np.array([LON0 + j * PAS for i in range(N) for j in range(N)])
    lat = np.array([LAT0 + i * PAS for i in range(N) for j in range(N)])
    u, v, lg, fv, rv, cl, way = [], [], [], [], [], [], []
    w = 1000
    for i in range(N):
        for j in range(N):
            for di, dj in ((0, 1), (1, 0)):
                a, b = (i, j), (i + di, j + dj)
                if b[0] >= N or b[1] >= N:
                    continue
                principale = di == 0 and i % 4 == 0
                for x, y in ((a, b), (b, a)):
                    u.append(idx(*x))
                    v.append(idx(*y))
                    lg.append(220.0)
                    fv.append(1.0 if principale else 0.75)
                    rv.append(REVETU if principale else NON_REVETU)
                    cl.append(CODE_CLASSE["tertiary" if principale else "residential"])
                    way.append(w)
                w += 1
    return Reseau(lon, lat, np.array(u), np.array(v), np.array(lg), np.array(fv), np.array(rv, dtype=np.int8),
                  np.zeros(len(u), dtype=np.int8), np.array(way, dtype=np.int64), np.array(cl, dtype=np.int8),
                  source="grille-test")


def flotte(benne=3, panne_benne=0, ampli=1, panne_ampli=0):
    return {
        "types": [
            {"type": "benne_tasseuse", "nombre": benne, "en_panne": panne_benne, "capacite_t": 8,
             "cout_km_fcfa": 900, "cout_jour_fcfa": 60000},
            {"type": "ampliroll", "nombre": ampli, "en_panne": panne_ampli, "capacite_t": 10,
             "cout_km_fcfa": 800, "cout_jour_fcfa": 50000},
        ],
        "depot": {"nom": "Garage test", "lon": LON0, "lat": LAT0},
        "decharges": [{"nom": "Décharge test", "lon": LON0 + (N - 1) * PAS, "lat": LAT0 + (N - 1) * PAS}],
    }


def params(**extra):
    base = {
        "population": {"total": 30000},
        "points_regroupement": {"nb_max": 8},
        "flotte": flotte(),
        "optimisation": {"duree_max_s": 3},
        # Réseau synthétique en grille : la demande ne doit pas dépendre de l'instantané Open Buildings réel.
        "demande": {"open_buildings": False},
        "zone": {"bbox": [LON0 - 0.01, LAT0 - 0.01, LON0 + N * PAS + 0.01, LAT0 + N * PAS + 0.01]},
    }
    for cle, val in extra.items():
        base[cle] = {**base.get(cle, {}), **val} if isinstance(val, dict) else val
    return charger(surcharges=base)


@pytest.fixture(scope="module")
def reseau():
    return grille()


def _plan(reseau, p, cx=None, precedent=None):
    return calcul.calculer(p, "test", cx, precedent=precedent, reseau_=reseau)


def _ctrl(plan):
    return {c["nom"]: c["ok"] for c in plan["controles"]}


def test_plan_de_reference(reseau):
    plan = _plan(reseau, params())
    c = _ctrl(plan)
    for nom in ("Capacité des points respectée", "Capacité des camions respectée", "Aucun camion en panne affecté",
                "Durée de travail respectée", "Budget mensuel respecté", "Temps de calcul < 30 s"):
        assert c[nom], nom
    assert 0 < len(plan["points"]) <= 8
    tournees = [t for j in plan["jours"] for t in j["tournees"]]
    assert tournees
    for t in tournees:
        assert t["arrets"][0]["type"] == "depot" and t["arrets"][-1]["type"] == "depot"
        assert t["arrets"][-2]["type"] == "vidage", "un camion rentre toujours vide"
        assert len(t["geometrie"]) > 1 and t["km"] > 0
    assert plan["demande"]["origine"] == "estimee"
    assert all(p["origine"] == "estimee" for p in plan["points"])


def test_point_ajoute_par_l_operateur_toujours_ouvert(reseau):
    """Un point ajouté sur la carte (paramètre `existants`) est imposé, même là où le solveur n'en mettrait pas,
    il reçoit des tournées et ne fait pas sauter le plafond des autres points."""
    lon, lat = LON0 + 10 * PAS, LAT0 + 10 * PAS  # coin nord-est, loin du dépôt
    p = params(points_regroupement={"nb_max": 3, "existants": [{"nom": "Ajouté-1", "lon": lon, "lat": lat}]},
               optimisation={"duree_max_s": 0})  # repli glouton
    plan = _plan(reseau, p)
    ajoute = [pt for pt in plan["points"] if pt["id"] == "Ajouté-1"]
    assert ajoute and ajoute[0]["existant"]
    assert abs(ajoute[0]["lon"] - lon) < PAS and abs(ajoute[0]["lat"] - lat) < PAS
    p_sat = params(points_regroupement={"nb_max": 3, "existants": [{"nom": "Ajouté-1", "lon": lon, "lat": lat}]})
    assert any(pt["id"] == "Ajouté-1" for pt in _plan(reseau, p_sat)["points"]), "imposé aussi avec CP-SAT"


def test_camions_en_panne_jamais_affectes(reseau):
    plan = _plan(reseau, params(flotte=flotte(benne=3, panne_benne=3, ampli=1, panne_ampli=0)))
    ids = {t["camion"] for j in plan["jours"] for t in j["tournees"]}
    assert ids <= {"ampliroll-01"}
    assert _ctrl(plan)["Aucun camion en panne affecté"]


def test_aucun_camion_le_plan_reste_executable(reseau):
    plan = _plan(reseau, params(flotte=flotte(benne=3, panne_benne=3, ampli=1, panne_ampli=1)))
    assert not any(j["tournees"] for j in plan["jours"])
    raisons = {n["raison"] for n in plan["non_servis"]}
    assert "Aucun camion disponible" in raisons


def test_troncons_fermes_jamais_empruntes(reseau):
    fermes = sorted({int(w) for w in reseau.way_id[reseau.revetement == REVETU]})[:10]
    plan = _plan(reseau, params(reseau={"troncons_fermes": fermes}))
    assert _ctrl(plan)["Aucun tronçon fermé emprunté"]


def test_pluies_voies_fermees_isolent_avec_raison(reseau):
    plan = _plan(reseau, params(reseau={"saison": "pluies", "fermer_non_revetu_pluies": True}))
    assert plan["non_servis"], "des quartiers deviennent inaccessibles"
    assert all(n.get("raison") for n in plan["non_servis"])
    assert _ctrl(plan)["Capacité des camions respectée"]


def test_depotoir_confirme_integre_a_une_tournee(reseau, tmp_path):
    cx = db.connecter(tmp_path / "t.sqlite")
    cx.execute(
        """INSERT INTO signalements (id, empreinte, feature_json, lon, lat, cree_le, recu_le, appareil, type_depot,
           volume, volume_m3, precision_m, origine, canal, statut) VALUES
           ('aaaaaaaa-0000-4000-8000-000000000001','x','{}',?,?,'2026-11-18T08:00:00Z','2026-11-18T08:01:00Z',
            'dev','menager','charrette',1.0,5,'terrain','pwa','confirme')""",
        (LON0 + 5 * PAS, LAT0 + 6 * PAS),
    )
    plan = _plan(reseau, params(), cx)
    types = [a["type"] for j in plan["jours"] for t in j["tournees"] for a in t["arrets"]]
    assert "depotoir" in types
    assert plan["indicateurs"]["depotoirs_confirmes"] == 1


def test_stabilite_du_plan(reseau):
    p = params()
    a = _plan(reseau, p)
    b = _plan(reseau, p, precedent=a)
    diff = calcul.resume_diff(a, b)
    assert diff["part_conservee"] >= 0.9


def test_api_calcul_du_plan(reseau, tmp_path):
    app = create_app(chemin_db=tmp_path / "api.sqlite", params=params(), dossier_photos=tmp_path / "ph",
                     reseau=reseau)
    with TestClient(app) as c:
        assert c.get("/api/plan/dernier").status_code == 404
        surcharges = {"population": {"total": 30000}, "flotte": flotte(), "optimisation": {"duree_max_s": 3},
                      "points_regroupement": {"nb_max": 8}}
        r = c.post("/api/plan/calculer", json={"scenario": None, "surcharges": surcharges})
        assert r.status_code == 200, r.text
        assert r.json()["difference"] is None
        r2 = c.post("/api/plan/calculer", json={"surcharges": surcharges})
        assert r2.json()["difference"]["plan_precedent"] == r.json()["id"]
        assert c.get("/api/plan/dernier").json()["id"] == r2.json()["id"]
        assert len(c.get("/api/plans").json()) == 2
        assert c.post("/api/plan/calculer", json={"scenario": "inconnu"}).status_code == 422


def test_repartition_k_ne_depasse_jamais_le_maximum():
    from app.plan.placement import _repartir_k

    vols = {f"z{i}": float(i + 1) for i in range(12)}
    for k_total in (1, 5, 8, 12, 150):
        k = _repartir_k(vols, k_total, 15)
        assert sum(k.values()) == min(k_total, 10**9) and all(v >= 0 for v in k.values())

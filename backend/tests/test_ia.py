"""Couche IA 8.5 / 8.2 : diagnostic déterministe, arbitrage NSGA-II, candidats par clustering."""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point, Polygon

from app.ai.arbitrage import arbitrer
from app.ai.candidats import proposer
from app.ai.diagnostic import diagnostiquer
from app.main import create_app
from app.plan import calcul
from app.plan.demande import Demande
from tests.test_plan import LAT0, LON0, PAS, flotte, grille, params


@pytest.fixture(scope="module")
def reseau():
    return grille()


@pytest.fixture(scope="module")
def plan(reseau):
    return calcul.calculer(params(), "test", None, reseau_=reseau)


def _codes(d):
    return {c["code"] for c in d["constats"]}


def test_diagnostic_flotte_reduite_chiffree(reseau):
    reference = params()
    crise = params(flotte=flotte(benne=3, panne_benne=2, ampli=1, panne_ampli=0))
    plan = calcul.calculer(crise, "test", None, reseau_=reseau)
    d = diagnostiquer(plan, crise, reseau, reference=reference)
    flotte_reduite = next(c for c in d["constats"] if c["code"] == "FLOTTE_REDUITE")
    assert flotte_reduite["chiffres"]["camions_perdus"] == 2
    assert "−2 camions" in flotte_reduite["message"]
    assert d["methode"] == "deterministe" and d["resume"]
    assert any(lv["levier"] == "camions_location" for lv in d["leviers"])


def test_diagnostic_sans_crise(plan, reseau):
    d = diagnostiquer(plan, params(), reseau, reference=params())
    assert "FLOTTE_REDUITE" not in _codes(d)
    assert "POINTS_ISOLES" not in _codes(d)
    # Les constats sont triés du plus grave au moins grave.
    ordre = {"critique": 0, "serieux": 1, "attention": 2, "info": 3}
    assert [ordre[c["gravite"]] for c in d["constats"]] == sorted(ordre[c["gravite"]] for c in d["constats"])


def test_arbitrage_pareto_deterministe(plan):
    from app.geo.zone import arrondissements

    p = params()
    a = arbitrer(p, plan, arrondissements(p), jours=5, population=6, generations=2)
    b = arbitrer(p, plan, arrondissements(p), jours=5, population=6, generations=2)
    assert a["front"] and a["front"] == b["front"]
    assert a["sans_levier"]["collecte_t_j"] >= 0
    if a["recommande"]:
        assert a["recommande"]["dans_budget"]
        assert a["surcharges_plan"]["flotte"]["types"]
    assert a["origine"] == "estimee"


def test_candidats_ia_dans_le_quartier_ajoute():
    poly = Polygon([(LON0, LAT0), (LON0 + 6 * PAS, LAT0), (LON0 + 6 * PAS, LAT0 + 6 * PAS), (LON0, LAT0 + 6 * PAS)])
    lon, lat = np.meshgrid(np.linspace(LON0 + PAS, LON0 + 5 * PAS, 6), np.linspace(LAT0 + PAS, LAT0 + 5 * PAS, 6))
    n = lon.size
    d = Demande(lon.ravel(), lat.ravel(), np.full(n, 500.0), np.full(n, 1.0), np.full(n, 0.4),
                np.array(["Quartier test"] * n, dtype=object), "test")
    centres = proposer(params(), d, zones_cibles={"Quartier test"})
    assert centres, "au moins un candidat proposé"
    assert all(poly.buffer(1e-4).contains(Point(x, y)) for x, y in centres)


def test_api_ia_et_exports(reseau, tmp_path):
    app = create_app(chemin_db=tmp_path / "ia.sqlite", params=params(), dossier_photos=tmp_path / "ph", reseau=reseau)
    with TestClient(app) as c:
        assert c.get("/api/ia/diagnostic").status_code == 404
        surcharges = {"population": {"total": 30000}, "flotte": flotte(), "optimisation": {"duree_max_s": 2},
                      "points_regroupement": {"nb_max": 8}}
        assert c.post("/api/plan/calculer", json={"surcharges": surcharges}).status_code == 200
        r = c.get("/api/ia/diagnostic")
        assert r.status_code == 200 and "constats" in r.json()
        assert c.get("/api/export/signalements_verifies.geojson").status_code == 200


def test_plan_relu_avec_ses_surcharges(reseau, tmp_path):
    """Un plan calculé avec des camions loués est diagnostiqué avec cette flotte, pas celle du scénario seul."""
    app = create_app(chemin_db=tmp_path / "s.sqlite", params=params(), dossier_photos=tmp_path / "ph", reseau=reseau)
    f = flotte()
    f["types"] = [*f["types"], {"type": "location", "nombre": 2, "en_panne": 0, "capacite_t": 8, "cout_km_fcfa": 0,
                                "cout_jour_fcfa": 180000}]
    surcharges = {"population": {"total": 30000}, "flotte": f, "optimisation": {"duree_max_s": 2},
                  "points_regroupement": {"nb_max": 8}}
    with TestClient(app) as c:
        plan = c.post("/api/plan/calculer", json={"surcharges": surcharges}).json()
        assert plan["surcharges"]["flotte"]["types"][-1]["type"] == "location"
        d = c.get("/api/ia/diagnostic", params={"plan_id": plan["id"]}).json()
        flotte_reduite = next(k for k in d["constats"] if k["code"] == "FLOTTE_REDUITE")
        assert "(6/30 disponibles)" in flotte_reduite["message"], "les 2 camions loués doivent être comptés"


def test_prediction_non_utilisee_sans_modele_entraine(reseau, tmp_path, monkeypatch):
    """Sans modèle LightGBM validé, le repli « densité » n'est PAS ajouté à la demande (double comptage)."""
    from app import config, db

    monkeypatch.setattr(config, "CACHE_DIR", tmp_path / "cache")
    cx = db.connecter(tmp_path / "p.sqlite")
    plan = calcul.calculer(params(), "test", cx, reseau_=reseau)
    info = plan["ia"]["prediction_depots"]
    assert info["utilisee"] is False
    assert info.get("methode") == "repli_densite" or "erreur" in info


def test_route_prediction_montee(reseau, tmp_path):
    app = create_app(chemin_db=tmp_path / "r.sqlite", params=params(), dossier_photos=tmp_path / "ph", reseau=reseau)
    chemins = set(app.openapi()["paths"])  # FastAPI ≥ 0.16x regroupe les routeurs inclus : passer par OpenAPI
    assert "/api/ia/prediction/mailles" in chemins and "/api/ia/prediction/entrainer" in chemins

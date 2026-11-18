"""Moteur multi-acteurs Mesa : reproductibilité, bilan matière, effets des événements, sorties et API."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api import simulations
from app.simulation_mesa.donnees import zone_fictive
from app.simulation_mesa.executer import simuler
from app.simulation_mesa.schemas import DemandeSimulation

ZONE = zone_fictive()


def lancer(evenements=(), **parametres):
    p = {"duree_jours": 40, "repetitions": 3, **parametres}
    return simuler(DemandeSimulation.model_validate({"parametres": p, "evenements": list(evenements)}), zone=ZONE)


def kpi(r, nom):
    return r.kpis[nom].moyenne


@pytest.fixture(scope="module")
def reference():
    return lancer()


def test_reproductible_a_graine_egale(reference):
    assert lancer().kpis == reference.kpis
    assert lancer(graine=7).kpis != reference.kpis


def test_bilan_matiere_ferme(reference):
    assert reference.kpis["ecart_bilan_matiere_m3"].p90 < 1e-6
    assert kpi(reference, "collectes_t_total") <= kpi(reference, "produits_t_total")


def test_intervalles_p10_p90(reference):
    for k in reference.kpis.values():
        assert k.p10 <= k.p90 + 1e-9
    serie = next(s for s in reference.series if s.nom == "collectes_t")
    assert len(serie.moyenne) == len(serie.p10) == len(serie.p90) == 40


def test_panne_reduit_la_collecte(reference):
    panne = lancer([{"type": "panne", "jour": 5, "camions": 3, "duree_jours": 20}])
    assert kpi(panne, "collectes_t_total") < kpi(reference, "collectes_t_total")
    assert kpi(panne, "sauvages_ajoutes_t_total") >= kpi(reference, "sauvages_ajoutes_t_total")
    assert any("Panne imposée" in j for j in panne.journal)


def test_pluies_hausse_volumes_et_points_inaccessibles(reference):
    pluie = lancer([{"type": "pluies", "jour": 1, "part_points_inaccessibles": 0.3}])
    assert kpi(pluie, "produits_t_total") > kpi(reference, "produits_t_total")
    assert any(f["properties"]["couche"] == "zones_affectees" for f in pluie.geojson["features"])
    assert any(n.motif == "Point de regroupement absent ou inaccessible" for n in pluie.non_servis)


def test_nouveau_quartier_ajoute_de_la_demande(reference):
    q = lancer([{"type": "nouveau_quartier", "jour": 10, "population": 40000, "nom": "Q-test",
                 "polygone": [[-1.50, 12.38], [-1.49, 12.38], [-1.49, 12.39]]}])
    assert kpi(q, "produits_t_total") > kpi(reference, "produits_t_total")
    assert any(f["properties"].get("nom") == "Q-test" and f["properties"]["origine"] == "synthetique"
               for f in q.geojson["features"])


def test_contrainte_budgetaire_et_flotte_reduite(reference):
    b = lancer([{"type": "budget", "jour": 5, "facteur": 0.3, "camions_retires": 2}])
    assert kpi(b, "collectes_t_total") < kpi(reference, "collectes_t_total")
    assert kpi(b, "budget_utilise_pct_final") > kpi(reference, "budget_utilise_pct_final")


def test_tarif_plus_bas_plus_d_abonnes(reference):
    moins_cher = lancer(prix_abonnement_fcfa=500)
    assert kpi(moins_cher, "taux_abonnement_pct_final") > kpi(reference, "taux_abonnement_pct_final")


def test_renfort_laabal_resorbe_plus(reference):
    renfort = lancer(renfort_laabal=1.0)
    assert kpi(renfort, "resorbes_t_total") > kpi(reference, "resorbes_t_total")


def test_origines_explicites(reference):
    assert reference.origine == "estimee" and reference.origine_donnees_entree == "synthetique"
    assert all(f["properties"]["origine"] in ("terrain", "estimee", "synthetique") for f in reference.geojson["features"])
    assert reference.non_servis and all(n.motif for n in reference.non_servis)


def test_validation_des_entrees():
    with pytest.raises(ValidationError):
        DemandeSimulation.model_validate({"parametres": {"taux_abonnement": 1.5}})
    with pytest.raises(ValidationError):
        DemandeSimulation.model_validate({"evenements": [{"type": "meteorite", "jour": 3}]})
    with pytest.raises(ValidationError):
        DemandeSimulation.model_validate({"evenements": [{"type": "nouveau_quartier", "jour": 3, "population": 10,
                                                          "polygone": [[0, 0], [1, 1]]}]})


def test_api_run_et_parametres(tmp_path):
    from contextlib import closing

    from app import db

    with closing(db.connecter(tmp_path / "x.sqlite")) as cx:
        app = FastAPI()
        app.state.cx = cx
        app.include_router(simulations.router)
        with TestClient(app) as c:
            d = c.get("/api/simulations/parametres").json()
            assert d["origine_donnees_entree"] == "synthetique"  # aucun plan en base : jeu factice
            assert "Toute la commune" in d["zones"] and d["provisoires"]
            r = c.post("/api/simulations/run", json={"parametres": {"duree_jours": 10, "repetitions": 2},
                                                     "evenements": [{"type": "panne", "jour": 2}]})
            assert r.status_code == 200
            assert r.json()["kpis"]["collectes_t_total"]["moyenne"] > 0
            assert c.post("/api/simulations/run", json={"parametres": {"duree_jours": 0}}).status_code == 422

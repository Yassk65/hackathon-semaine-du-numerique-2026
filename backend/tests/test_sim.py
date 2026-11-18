"""Simulation multi-acteurs : conservation de la matière, déterminisme, réactions aux événements."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.plan import calcul
from app.sim.executer import simuler
from app.sim.modele import ModeleOuaga
from tests.test_plan import flotte, grille, params


@pytest.fixture(scope="module")
def reseau():
    return grille()


@pytest.fixture(scope="module")
def plan(reseau):
    return calcul.calculer(params(), "test", None, reseau_=reseau)


def test_conservation_de_la_matiere(plan):
    m = ModeleOuaga(params(), plan, graine=1)
    for _ in range(20):
        m.step()
        j = m.jour
        # Tout ce qui est produit est soit livré à un point, soit en dépôt sauvage, soit dans les autres filières.
        assert j.genere_t == pytest.approx(j.precollecte_t + j.sauvage_ajoute_t + j.autres_filieres_t, rel=1e-9)
        assert all(p.stock <= p.capacite + 1e-9 for p in m.points.values())
        assert all(v >= -1e-9 for v in m.sauvage.values())


def test_meme_graine_memes_resultats(plan):
    a = simuler(params(), plan, jours=15, repetitions=2)
    b = simuler(params(), plan, jours=15, repetitions=2)
    assert a["indicateurs"] == b["indicateurs"]


def test_pannes_reduisent_la_collecte(plan):
    sans = simuler(params(flotte={**flotte(), "taux_panne_journalier": 0.0}), plan, jours=20, repetitions=2)
    avec = simuler(params(flotte={**flotte(), "taux_panne_journalier": 0.6}), plan, jours=20, repetitions=2)
    assert avec["synthese"]["dechets_collectes_t"]["moyenne"] < sans["synthese"]["dechets_collectes_t"]["moyenne"]
    assert avec["synthese"]["tournees_non_assurees"]["moyenne"] > 0


def test_sans_point_tout_le_pre_collecte_finit_en_depot_sauvage(plan):
    vide = {**plan, "points": [], "jours": [],
            "non_servis": [{"type": "mailles", "zone": "Z", "population": 10000, "raison": "test"}]}
    r = simuler(params(), vide, jours=10, repetitions=1)
    assert r["synthese"]["dechets_collectes_t"]["moyenne"] == 0
    assert r["synthese"]["dechets_sauvages_ajoutes_t"]["moyenne"] > 0


def test_plus_de_laabal_moins_de_depotoirs(plan):
    peu = simuler(params(laabal={"effectif": 10}), plan, jours=30, repetitions=1)
    beaucoup = simuler(params(laabal={"effectif": 2000}), plan, jours=30, repetitions=1)
    assert beaucoup["synthese"]["stock_sauvage_final_m3"]["moyenne"] < peu["synthese"]["stock_sauvage_final_m3"]["moyenne"]


def test_api_simulation(reseau, tmp_path):
    app = create_app(chemin_db=tmp_path / "s.sqlite", params=params(), dossier_photos=tmp_path / "ph", reseau=reseau)
    with TestClient(app) as c:
        assert c.post("/api/simulation", json={}).status_code == 404
        surcharges = {"population": {"total": 30000}, "flotte": flotte(), "optimisation": {"duree_max_s": 2},
                      "points_regroupement": {"nb_max": 8}}
        plan_id = c.post("/api/plan/calculer", json={"surcharges": surcharges}).json()["id"]
        r = c.post("/api/simulation", json={"plan_id": plan_id, "jours": 10, "repetitions": 2, "surcharges": surcharges})
        assert r.status_code == 200, r.text
        corps = r.json()
        assert len(corps["indicateurs"]["stock_sauvage_m3"]["moyenne"]) == 10
        assert corps["origine"] == "estimee" and corps["hypotheses"]
        assert c.post("/api/simulation", json={"jours": 1000}).status_code == 422

"""Simulation multi-agents : conservation de la matière, déterminisme, cycle de vie des dépotoirs,
événements datés, budget, KPI et export GeoJSON."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.params.models import EvenementSim
from app.plan import calcul
from app.sim.depotoirs import RESORBE
from app.sim.executer import avec_evenements, etat_geojson, executer, simuler
from app.sim.modele import Leviers, ModeleOuaga
from tests.test_plan import LAT0, LON0, flotte, grille, params


@pytest.fixture(scope="module")
def reseau():
    return grille()


@pytest.fixture(scope="module")
def plan(reseau):
    return calcul.calculer(params(), "test", None, reseau_=reseau)


def evenement(**kw) -> EvenementSim:
    return EvenementSim(**kw)


def test_conservation_de_la_matiere(plan):
    m = ModeleOuaga(params(), plan, graine=1)
    for _ in range(25):
        m.step()
        j = m.jour
        # Tout ce qui est produit est livré à un point, apporté par un non-abonné, jeté, parti ailleurs ou en attente.
        assert j.genere_t == pytest.approx(j.precollecte_t + j.apport_volontaire_t + j.sauvage_ajoute_t
                                           + j.autres_filieres_t + j.variation_attente_t, rel=1e-9)
        assert all(p.stock <= p.capacite + 1e-9 for p in m.points.values())
        assert (m.depotoirs.vue("volume") >= -1e-9).all()
        assert (m.g["attente"] >= -1e-9).all()


def test_meme_graine_memes_resultats(plan):
    a = simuler(params(), plan, jours=15, repetitions=2)
    b = simuler(params(), plan, jours=15, repetitions=2)
    assert a["indicateurs"] == b["indicateurs"]
    assert a["journal"] == b["journal"]


def test_cycle_de_vie_et_verification_avant_camion(plan):
    m, _ = executer(params(), plan, 30, graine=3)
    d = m.depotoirs
    statut, signale, verifie, evacue = d.vue("statut"), d.vue("signale"), d.vue("verifie"), d.vue("evacue")
    # Rien n'est enlevé sans validation Laabal (les pièges et fausses alertes ne mobilisent pas de camion).
    assert (verifie[d.vue("volume_enleve") > 0] >= 0).all()
    # Ordre des étapes respecté.
    assert (verifie[verifie >= 0] >= signale[verifie >= 0]).all()
    resorbes = statut == RESORBE
    assert resorbes.any()
    assert (evacue[resorbes] >= verifie[resorbes]).all()


def test_signalements_pieges_et_doublons_comptes(plan):
    r = simuler(params(), plan, jours=20, repetitions=1)
    s = r["synthese"]
    assert s["signalements_recus"]["moyenne"] > 0
    assert s["deplacements_evites"]["moyenne"] >= s["pieges_detectes"]["moyenne"]
    for cle in ("taux_resorption_nombre", "taux_resorption_volume", "part_collectee"):
        assert 0 <= s[cle]["moyenne"] <= 1
    assert s["temps_moyen_intervention_j"]["moyenne"] >= 0
    assert set(r["couts_par_poste"]) >= {"equipes", "carburant", "traitement", "brigade"}
    total = sum(v["moyenne"] for v in r["couts_par_poste"].values())
    assert total == pytest.approx(s["cout_total_fcfa"]["moyenne"], rel=1e-3)


def test_intervention_differee(plan):
    p = params()
    temoin = simuler(p, plan, jours=8, repetitions=2)
    variante = simuler(p, plan, jours=8, repetitions=2, leviers=Leviers(camions_location=1), jour_intervention=4)
    for cle, serie in temoin["indicateurs"].items():
        assert serie["moyenne"][:3] == variante["indicateurs"][cle]["moyenne"][:3], cle
    assert variante["indicateurs"]["cout_leviers_fcfa"]["moyenne"][3:] == [p.flotte.location_cout_jour_fcfa] * 5
    assert any(e["type"] == "intervention" for e in variante["journal"])


def test_pannes_reduisent_la_collecte(plan):
    sans = simuler(params(flotte={**flotte(), "taux_panne_journalier": 0.0}), plan, jours=20, repetitions=2)
    avec = simuler(params(flotte={**flotte(), "taux_panne_journalier": 0.6}), plan, jours=20, repetitions=2)
    assert avec["synthese"]["dechets_collectes_t"]["moyenne"] < sans["synthese"]["dechets_collectes_t"]["moyenne"]
    assert avec["synthese"]["tournees_non_assurees"]["moyenne"] > 0


def test_evenement_panne_date(plan):
    p = avec_evenements(params(flotte={**flotte(), "taux_panne_journalier": 0.0}),
                        [evenement(type="panne", jour=3, camions=2, duree_jours=3)])
    m, serie = executer(p, plan, 8, graine=1, journaliser=True)
    assert [round(e["camions_en_panne"]) for e in serie[:2]] == [0, 0]
    assert [e["camions_en_panne"] for e in serie[2:6]] == [2, 2, 2, 0]
    assert serie[2]["reoptimisations"] >= 1
    assert any(e["jour"] == 3 and "Panne de 2" in e["message"] for e in m.journal)


def test_evenement_pluies(plan):
    p = avec_evenements(params(simulation={"pluies": {"baisse_capacite_camions": 0.3, "part_points_inaccessibles": 1.0,
                                                      "ruissellement_jour": 0.02}}),
                        [evenement(type="pluies", jour=4, fin=6)])
    _, serie = executer(p, plan, 8, graine=1)
    assert [e["pluie"] for e in serie] == [0, 0, 0, 1, 1, 1, 0, 0]
    assert all(e["caniveaux_t"] > 0 for e in serie[3:6]) and serie[1]["caniveaux_t"] == 0
    assert serie[4]["points_inaccessibles"] == len(plan["points"])  # tous inondables dans ce test
    assert serie[1]["points_inaccessibles"] == 0


def test_pluie_interrompt_toute_la_collecte(plan):
    p = avec_evenements(params(simulation={"pluies": {"baisse_capacite_camions": 1.0}}),
                        [evenement(type="pluies", jour=1, fin=1)])
    m, serie = executer(p, plan, 1, graine=1)
    assert serie[0]["collecte_t"] == 0
    routes = [f["properties"] for f in etat_geojson(m)["features"] if f["properties"]["couche"] == "tournees"]
    assert routes and all(r["etat"] == "non_assuree" and r["camion_executant"] is None for r in routes)


def test_evenement_nouveau_quartier(plan):
    carre = [(LON0, LAT0), (LON0 + 0.004, LAT0), (LON0 + 0.004, LAT0 + 0.004), (LON0, LAT0 + 0.004)]
    p = avec_evenements(params(simulation={"mairie": {"delai_implantation_point_jours": 2}}),
                        [evenement(type="nouveau_quartier", jour=3, nom="Quartier test", population=8000, polygone=carre)])
    m, serie = executer(p, plan, 8, graine=1, journaliser=True)
    assert "Quartier test" in m.zones and "QN-01" in m.points
    assert serie[1]["genere_t"] < serie[3]["genere_t"]  # la population du quartier produit dès le jour 3
    assert not m.points["QN-01"].dans_plan
    assert any(e["type"] == "point_ouvert" and e["jour"] == 5 for e in m.journal)
    geo = etat_geojson(m, None, "test")
    nouveaux = [f for f in geo["features"] if f["properties"]["couche"] == "secteurs" and f["properties"]["nouveau"]]
    assert nouveaux and nouveaux[0]["properties"]["point_propose"] == "QN-01"


def test_budget_en_alerte_passe_en_mode_economie(plan):
    m, serie = executer(params(budget={"mensuel_fcfa": 1000}), plan, 5, graine=1, journaliser=True)
    assert serie[-1]["mode_economie"] == 1 and serie[-1]["budget_consomme"] > 1
    assert any(e["type"] == "budget" for e in m.journal)
    r = simuler(params(budget={"mensuel_fcfa": 1000}), plan, jours=5, repetitions=1)
    assert r["synthese"]["ecart_budget_mensuel_fcfa"]["moyenne"] < 0  # dépassement projeté


def test_sans_point_tout_le_pre_collecte_finit_en_depot_sauvage(plan):
    vide = {**plan, "points": [], "jours": [],
            "non_servis": [{"type": "mailles", "zone": "Z", "population": 10000, "lon": LON0, "lat": LAT0,
                            "raison": "test"}]}
    r = simuler(params(), vide, jours=10, repetitions=1)
    assert r["synthese"]["part_collectee"]["moyenne"] == 0  # aucun point à vider
    assert r["synthese"]["dechets_sauvages_ajoutes_t"]["moyenne"] > 0
    # Les camions restent utiles : ils enlèvent les dépotoirs validés par la brigade.
    assert r["synthese"]["dechets_collectes_t"]["moyenne"] == r["synthese"]["enleves_depotoirs_camions_t"]["moyenne"]


def test_plus_de_laabal_moins_de_depotoirs(plan):
    peu = simuler(params(laabal={"effectif": 10}), plan, jours=30, repetitions=1)
    beaucoup = simuler(params(laabal={"effectif": 2000}), plan, jours=30, repetitions=1)
    assert beaucoup["synthese"]["stock_sauvage_final_m3"]["moyenne"] < peu["synthese"]["stock_sauvage_final_m3"]["moyenne"]


def test_geojson_couches(plan):
    m, _ = executer(params(), plan, 6, graine=1)
    geo = etat_geojson(m, None, "test")
    couches = {f["properties"]["couche"] for f in geo["features"]}
    assert {"points_regroupement", "depotoirs", "tournees"} <= couches
    point = next(f for f in geo["features"] if f["properties"]["couche"] == "points_regroupement")
    assert 0 <= point["properties"]["remplissage"] <= 1 and point["properties"]["statut"]
    statuts = {f["properties"]["statut"] for f in geo["features"] if f["properties"]["couche"] == "depotoirs"}
    assert statuts <= {"detecte", "signale", "verifie", "en_evacuation", "resorbe"}
    assert geo["metadata"]["crs"] == "EPSG:4326"


def test_api_simulation(reseau, tmp_path):
    app = create_app(chemin_db=tmp_path / "s.sqlite", params=params(), dossier_photos=tmp_path / "ph", reseau=reseau)
    with TestClient(app) as c:
        assert c.post("/api/simulation", json={}).status_code == 404
        surcharges = {"population": {"total": 30000}, "flotte": flotte(), "optimisation": {"duree_max_s": 2},
                      "points_regroupement": {"nb_max": 8}}
        plan_id = c.post("/api/plan/calculer", json={"surcharges": surcharges}).json()["id"]
        evenements = [{"type": "panne", "jour": 2, "camions": 1, "duree_jours": 2},
                      {"type": "pluies", "jour": 4, "fin": 6}]
        r = c.post("/api/simulation", json={"plan_id": plan_id, "jours": 10, "repetitions": 2, "surcharges": surcharges,
                                            "evenements": evenements})
        assert r.status_code == 200, r.text
        corps = r.json()
        assert len(corps["indicateurs"]["stock_sauvage_m3"]["moyenne"]) == 10
        assert corps["origine"] == "estimee" and corps["hypotheses"] and corps["journal"]
        assert len(corps["evenements"]) == 2
        assert c.post("/api/simulation", json={"jours": 1000}).status_code == 422
        trop_tard = c.post("/api/simulation", json={"plan_id": plan_id, "jours": 5, "surcharges": surcharges,
                                                    "evenements": [{"type": "pluies", "jour": 8, "fin": 9}]})
        assert trop_tard.status_code == 422
        incomplet = c.post("/api/simulation", json={"plan_id": plan_id, "evenements": [{"type": "panne", "jour": 2}]})
        assert incomplet.status_code == 422
        geo = c.post("/api/simulation/geojson", json={"plan_id": plan_id, "jours": 10, "jour": 5, "surcharges": surcharges,
                                                      "evenements": evenements})
        assert geo.status_code == 200 and geo.headers["content-type"].startswith("application/geo+json")
        assert geo.json()["metadata"]["jour"] == 5

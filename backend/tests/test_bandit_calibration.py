"""Bandit et calage sur un quartier fictif et des observations de vérité connue."""

import json

import numpy as np
import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.ai import bandit, calibration
from app.api.ia_avancee import router
from app.params.loader import charger
from app.plan import calcul
from tests.test_plan import grille, params


@pytest.fixture(scope="module")
def quartier():
    r = grille()
    p = params(optimisation={"duree_max_s": 0}, reseau={"saison": "pluies"},
               abonnement={"taux_initial": 0.6}, laabal={"effectif": 0},
               simulation={"stock_sauvage_initial_m3": 0, "volume_depotoir_m3": 0.5})
    return p, calcul.calculer(p, reseau_=r), r


def test_linucb_apprend_deux_bras_selon_la_saison():
    politique = bandit.LinUCB()
    for _ in range(100):
        for indice, saison in enumerate((0, 1)):
            x = np.array([1, saison, 0.4, 1, 0.5])
            bras = politique.choisir(x)
            politique.observer(bras, x, float(bras == indice + 2))
    for saison in (0, 1):
        x = np.array([1, saison, 0.4, 1, 0.5])
        assert np.argmax(politique.coefficients() @ x) == saison + 2


def test_recommandation_et_replis(quartier, tmp_path):
    p, plan, r = quartier
    chemin = tmp_path / "bandit.json"
    resultat = bandit.recommander(p, plan, chemin, r)
    assert resultat["methode"] == "repli"
    assert resultat["surcharges"] == bandit.surcharges(charger().reseau.penalite_non_revetu_pluies)
    x = bandit.contexte(p, plan, r)
    assert 0 < x[2] < 1
    coefficients = np.zeros((6, 5))
    coefficients[2, 0] = 0.1
    modele = {"validation": {"gain_moyen": 0.1}, "contextes": [x.tolist()],
              "coefficients": coefficients.tolist(), "reseau": r.source}
    chemin.write_text(json.dumps(modele))
    assert bandit.recommander(p, plan, chemin, r)["bras"] == bandit.POIDS[2]
    assert bandit.recommander(p, {**plan, "points": []}, chemin, r)["methode"] == "repli"
    modele["validation"]["gain_moyen"] = 0
    chemin.write_text(json.dumps(modele))
    assert bandit.recommander(p, plan, chemin, r)["methode"] == "repli"


def test_entrainement_reproductible(quartier, tmp_path):
    p, _, r = quartier
    reserve = p.model_copy(update={"population": p.population.model_copy(update={"total": 31500})})
    chemin = tmp_path / "bandit.json"
    options = {"reseau": r, "jours": 12, "passages": 3, "chemin": chemin}
    bilan = bandit.entrainer([p], [reserve], **options)
    premier = chemin.read_text()
    assert bandit.entrainer([p], [reserve], **options) == bilan
    assert chemin.read_text() == premier
    assert 0 <= bilan["reference_moyenne"] <= 1
    with pytest.raises(ValueError, match="validation"):
        bandit.entrainer([p], [p], **options)


def test_calage_retrouve_les_parametres_et_produit_un_yaml(quartier, tmp_path):
    p, plan, _ = quartier
    # Des points éloignés et plusieurs dates rendent les deux effets d'abonnement discernables.
    plan = {**plan, "points": [{**pt, "distance_moy_m": 1500} for pt in plan["points"]]}
    connus = dict(zip(calibration.NOMS, [0.85, 0.11, 0.52], strict=True))
    verite = p.model_copy(update={"abonnement": p.abonnement.model_copy(update=connus)})
    observations = [calibration.Observation(indicateur=nom, jour=j, valeur=0, echelle=echelle,
                                            statut="provisoire", source="simulation sur grille")
                    for nom, j, echelle in [("taux_abonnement", 3, 0.01), ("taux_abonnement", 14, 0.01),
                                           ("depotoirs_confirmes_km2", 14, 0.03)]]
    cibles = calibration.indicateurs(verite, plan, observations, calibration.superficie(p))
    observations = [o.model_copy(update={"valeur": float(v)}) for o, v in zip(observations, cibles, strict=True)]
    chemin = tmp_path / "calibrated.yaml"
    resultat = calibration.caler(p, plan, observations, chemin=chemin)
    assert yaml.safe_load(chemin.read_text(encoding="utf-8")) == resultat
    assert resultat["statut"] == "provisoire"
    estime = resultat["surcharges"]["abonnement"]
    for (nom, valeur), tolerance in zip(connus.items(), [0.10, 0.02, 0.04], strict=True):
        assert estime[nom] == pytest.approx(valeur, abs=tolerance)
        bas, haut = resultat["intervalles_p05_p95"][nom]
        assert bas <= haut
    assert resultat["ecart_normalise_cale"] < resultat["ecart_normalise_reference"]
    assert charger(surcharges=resultat["surcharges"]).abonnement.sensibilite_distance == estime["sensibilite_distance"]
    bis = calibration.caler(p, plan, observations, chemin=chemin)
    assert bis["surcharges"] == resultat["surcharges"]
    assert bis["intervalles_p05_p95"] == resultat["intervalles_p05_p95"]


def test_routeur_sur_base_injectee(quartier, tmp_path, monkeypatch):
    _, plan, r = quartier
    app = FastAPI()
    app.include_router(router)
    cx = db.connecter(tmp_path / "api.sqlite")
    app.state.cx, app.state.reseau = cx, r
    with TestClient(app) as client:
        assert client.get("/api/ia/bandit/recommandation?plan_id=1").status_code == 404
        identifiant = calcul.enregistrer(cx, {**plan, "scenario": "reference",
                                              "surcharges": {"population": {"total": 12345}}})
        monkeypatch.setattr(bandit, "entrainer", lambda *args, **kw: {"base_injectee": kw["cx"] is cx})
        assert client.post("/api/ia/bandit/entrainer").json()["validation"]["base_injectee"]
        monkeypatch.setattr(bandit, "recommander", lambda p, plan, reseau: {"population": p.population.total})
        assert client.get(f"/api/ia/bandit/recommandation?plan_id={identifiant}").json()["population"] == 12345
        monkeypatch.setattr(calibration, "caler", lambda p, plan, obs: {"id": plan["id"]})
        assert client.post("/api/ia/calibration").json()["id"] == identifiant
    cx.close()

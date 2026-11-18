"""Réglages de la mairie : validation, écriture, traçabilité, retour aux hypothèses, droits d'accès."""

import json

import pytest

from app import config
from app.params import reglages as rg
from app.params.loader import ErreurParametres, charger, dict_effectif


@pytest.fixture
def isole(tmp_path, monkeypatch):
    """Copie de base.yaml dans un dossier temporaire : rien n'est écrit dans le dépôt."""
    params_dir, data_dir = tmp_path / "params", tmp_path / "data"
    params_dir.mkdir()
    (params_dir / "base.yaml").write_text((config.PARAMS_DIR / "base.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(config, "PARAMS_DIR", params_dir)
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setenv("OUAGA_REGLAGES", "1")
    return params_dir


def _flotte(nombre_benne=12, cout_km=700):
    f = dict_effectif(avec_reglages=False)["flotte"]
    types = [dict(t) for t in f["types"]]
    types[0].update(nombre=nombre_benne, cout_km_fcfa=cout_km)
    return {"types": types, "heures_service": 7}


def test_enregistrer_puis_relire(isole):
    rg.enregistrer({"flotte": _flotte(), "budget": {"mensuel_fcfa": 300_000_000}}, ["flotte.types"], "Mairie", "Flotte réelle 2026")
    p = charger()
    benne = next(t for t in p.flotte.types if t.type == "benne_tasseuse")
    assert benne.nombre == 12 and benne.cout_km_fcfa == 700 and p.flotte.heures_service == 7
    assert p.budget.mensuel_fcfa == 300_000_000
    assert "flotte.types" in p.meta.confirmes
    entree, = rg.journal()
    assert entree["auteur"] == "Mairie" and entree["motif"] == "Flotte réelle 2026"
    assert any(d["chemin"] == "budget.mensuel_fcfa" for d in entree["differences"])


def test_scenario_s_applique_par_dessus_les_reglages(isole):
    rg.enregistrer({"flotte": _flotte(nombre_benne=12)}, [], "Mairie", "essai")
    p = charger(surcharges={"budget": {"mensuel_fcfa": 1e8}})
    assert p.budget.mensuel_fcfa == 1e8 and next(t for t in p.flotte.types if t.type == "benne_tasseuse").nombre == 12


def test_saisie_incoherente_refusee_sans_rien_ecrire(isole):
    f = _flotte()
    f["types"][0]["en_panne"] = 99  # plus de camions en panne que de camions
    with pytest.raises(ErreurParametres):
        rg.enregistrer({"flotte": f}, [], "Mairie", "erreur de saisie")
    assert not (isole / rg.FICHIER).exists()
    with pytest.raises(ErreurParametres):
        rg.enregistrer({"flotte": _flotte()}, [], "Mairie", "")  # motif obligatoire
    with pytest.raises(ErreurParametres):
        rg.enregistrer({"flotte": _flotte()}, ["zone.bbox"], "Mairie", "chemin interdit")


def test_champs_hors_liste_ignores(isole):
    rg.enregistrer({"flotte": {**_flotte(), "depot": {"nom": "x", "lon": 0, "lat": 0}}, "zone": {"ville": "Autre"}},
                   [], "Mairie", "essai")
    p = charger()
    assert p.zone.ville == "Ouagadougou" and p.flotte.depot.lon != 0


def test_retour_aux_hypotheses(isole):
    base = charger()
    rg.enregistrer({"flotte": _flotte(nombre_benne=3)}, [], "Mairie", "essai")
    rg.reinitialiser("Mairie", "retour")
    assert charger().flotte.types == base.flotte.types
    assert [e["action"] for e in rg.journal()] == ["retour aux hypothèses", "modification"]


def test_api_et_droits(isole, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(chemin_db=isole.parent / "x.sqlite")) as c:
        vue = c.get("/api/parametres/reglages").json()
        assert vue["valeurs"]["flotte"]["types"] and not vue["modifie"]
        assert "flotte.types" in vue["confirmables"] and vue["champs"]["budget.mensuel_fcfa"]["unite"]
        r = c.put("/api/parametres/reglages", json={"flotte": _flotte(nombre_benne=8), "motif": "Audit flotte"})
        assert r.status_code == 200 and r.json()["modifie"]
        mauvais = _flotte()
        mauvais["types"][0]["capacite_t"] = -1
        r = c.put("/api/parametres/reglages", json={"flotte": mauvais, "motif": "x" * 5})
        assert r.status_code == 422 and "capacite_t" in r.json()["detail"]
        assert c.delete("/api/parametres/reglages").json()["modifie"] is False
    lignes = (isole.parent / "data" / rg.JOURNAL).read_text(encoding="utf-8").splitlines()
    assert len(lignes) == 2 and json.loads(lignes[0])["motif"] == "Audit flotte"

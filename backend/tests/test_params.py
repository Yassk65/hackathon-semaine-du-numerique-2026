from __future__ import annotations

import pytest
import yaml

from app.params.docs import generer_markdown, inventaire
from app.params.loader import ErreurParametres, charger, fusion, lister_scenarios


def test_base_valide(params):
    assert params.flotte.disponibles == 30
    assert params.reseau.saison == "seche"


@pytest.mark.parametrize("scenario", lister_scenarios())
def test_chaque_scenario_se_charge(scenario):
    charger(scenario)


def test_heritage_crise_jury():
    p = charger("crise_jury")
    assert p.flotte.disponibles == 21
    assert p.reseau.saison == "pluies"
    assert len(p.quartiers_ajoutes) == 1
    assert p.meta.nom.startswith("Crise")


def test_fusion_remplace_les_listes_et_fusionne_les_dicts():
    assert fusion({"a": {"x": 1, "y": 2}, "l": [1, 2]}, {"a": {"y": 3}, "l": [9]}) == {"a": {"x": 1, "y": 3}, "l": [9]}


def test_panne_superieure_a_la_flotte_refusee():
    with pytest.raises(ErreurParametres, match="en_panne"):
        charger(surcharges={"flotte": {"types": [{"type": "x", "nombre": 2, "en_panne": 3, "capacite_t": 8,
                                                    "cout_km_fcfa": 1, "cout_jour_fcfa": 1}]}})


def test_champ_inconnu_refuse():
    with pytest.raises(ErreurParametres, match="(?i)extra"):
        charger(surcharges={"budget": {"mensuel_fcfa": 1, "faute_de_frappe": 2}})


def test_parametre_manquant_refuse(tmp_path):
    from app import config

    brut = yaml.safe_load((config.PARAMS_DIR / "base.yaml").read_text(encoding="utf-8"))
    del brut["dechets"]["densite_kg_m3"]
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "base.yaml").write_text(yaml.safe_dump(brut, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ErreurParametres, match="densite_kg_m3"):
        charger(params_dir=tmp_path)


def test_statut_confirme_via_meta():
    p = charger(surcharges={"meta": {"confirmes": ["flotte"]}})
    lignes = {l["chemin"]: l for l in inventaire(p)}
    assert lignes["flotte.types"]["statut"] == "confirme"
    assert lignes["budget.mensuel_fcfa"]["statut"] == "provisoire"
    assert all(l["unite"] and l["source"] for l in lignes.values())


def test_schema_md_a_jour():
    from app import config

    assert (config.PARAMS_DIR / "SCHEMA.md").read_text(encoding="utf-8") == generer_markdown(), (
        "params/SCHEMA.md est obsolète : lancer `python -m app.params.docs`"
    )

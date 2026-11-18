"""Coût des tournées : vérifiable à la main, équipage facturé une fois par camion et par jour, cas zéro tonne."""

import pytest

from app.plan import calcul
from app.plan import tournees as tr
from tests.test_plan import _plan, flotte, grille, params


@pytest.fixture(scope="module")
def reseau():
    return grille()


class _Camion:
    def __init__(self, ident, typ, jour, km):
        self.id, self.type, self.cout_jour_fcfa, self.cout_km_fcfa, self.capacite_t = ident, typ, jour, km, 8


def _tournee(camion, km, voyages, tonnes):
    t = tr.Tournee(camion, [{"type": "point"}] * 3, [], 4.0, tonnes, voyages)
    t.km = km
    return t


def test_calcul_a_la_main_et_plusieurs_sorties():
    """Un camion qui fait 3 sorties dans la journée paie UN équipage ; le kilométrage s'additionne."""
    a = _Camion("benne_tasseuse-01", "benne_tasseuse", 60000, 900)
    b = _Camion("ampliroll-01", "ampliroll", 50000, 800)
    jours = [tr.ResultatJour(0, "test", [_tournee(a, 100, 3, 20), _tournee(b, 50, 1, 9)], [], 0.0),
             tr.ResultatJour(1, "test", [_tournee(a, 80, 2, 15)], [], 0.0)]
    p = params()
    c = calcul.detail_couts(jours, p, 2, [])
    # Jour 1 : 60 000 + 50 000 d'équipages + 100×900 + 50×800 ; jour 2 : 60 000 + 80×900 ; moyenne sur 2 jours.
    assert c["equipages_j_fcfa"] == (60000 + 50000 + 60000) / 2
    assert c["kilometres_j_fcfa"] == (100 * 900 + 50 * 800 + 80 * 900) / 2
    assert c["total_j_fcfa"] == c["equipages_j_fcfa"] + c["kilometres_j_fcfa"]
    assert c["camions_jour"] == 3 and c["doublons_facturation_evites"] == 0
    assert c["tonnes_j"] == 22 and c["cout_par_tonne_fcfa"] == round(c["total_j_fcfa"] / 22)


def test_camion_en_double_le_meme_jour_un_seul_equipage():
    a = _Camion("benne_tasseuse-01", "benne_tasseuse", 60000, 900)
    jours = [tr.ResultatJour(0, "test", [_tournee(a, 10, 1, 5), _tournee(a, 10, 1, 5)], [], 0.0)]
    c = calcul.detail_couts(jours, params(), 1, [])
    assert c["equipages_j_fcfa"] == 60000 and c["doublons_facturation_evites"] == 1


def test_zero_tonne():
    c = calcul.detail_couts([tr.ResultatJour(0, "test", [], [], 0.0)], params(), 1, [])
    assert c["total_j_fcfa"] == 0 and c["cout_par_tonne_fcfa"] is None and c["cout_par_tonne_motif"]


def test_plan_reel_coherent(reseau):
    """Sur un plan calculé : total = somme des tournées / jours ; aucun camion facturé deux fois le même jour."""
    plan = _plan(reseau, params(flotte=flotte(benne=3, ampli=1)))
    c, n = plan["couts"], len(plan["jours"])
    total = sum(t["cout_fcfa"] for j in plan["jours"] for t in j["tournees"]) / n
    assert c["total_j_fcfa"] == pytest.approx(total, abs=1)
    assert c["doublons_facturation_evites"] == 0
    for j in plan["jours"]:
        ids = [t["camion"] for t in j["tournees"]]
        assert len(ids) == len(set(ids))
        for t in j["tournees"]:
            assert t["cout_fcfa"] == pytest.approx(t["cout_equipage_fcfa"] + t["cout_km_fcfa"], abs=1)
    assert plan["indicateurs"]["cout_j_fcfa"] == c["total_j_fcfa"]
    assert plan["indicateurs"]["vehicules_uniques"] >= 1 and plan["indicateurs"]["sorties_j"] >= 1
    assert c["investissement_points"]["total_fcfa"] == c["investissement_points"]["points_a_installer"] * \
        c["investissement_points"]["cout_unitaire_fcfa"]

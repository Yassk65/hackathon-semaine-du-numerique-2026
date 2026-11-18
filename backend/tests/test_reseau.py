"""Graphe routier : saisons, fermetures, matrices — sur un petit réseau fictif (pas besoin d'OSM)."""

from __future__ import annotations

import numpy as np
import pytest

from app.geo.reseau import (
    NON_REVETU,
    REVETEMENT_DEDUIT,
    REVETEMENT_SOURCE_OSM,
    REVETU,
    Reseau,
    classer_revetement,
)
from app.params.loader import charger

#   0 ──primary, revêtu, 1000 m── 1 ──residential, NON revêtu, 1000 m── 2
#   └──tertiary, revêtu, 1500 m── 3 ──tertiary, revêtu, 1500 m─────────┘
#   + 4 : impasse reliée à 2 par une piste (track, non revêtue)
ARETES = [  # (u, v, longueur, facteur, revetement, way)
    (0, 1, 1000, 1.3, REVETU, 10), (1, 2, 1000, 0.75, NON_REVETU, 11),
    (0, 3, 1500, 1.0, REVETU, 12), (3, 2, 1500, 1.0, REVETU, 13),
    (2, 4, 300, 0.5, NON_REVETU, 14),
]


def _reseau() -> Reseau:
    aller_retour = ARETES + [(v, u, lg, f, r, w) for (u, v, lg, f, r, w) in ARETES]
    a = np.array(aller_retour, dtype=float)
    return Reseau(
        lon=np.array([-1.53, -1.52, -1.51, -1.525, -1.505]), lat=np.array([12.37, 12.37, 12.37, 12.36, 12.37]),
        u=a[:, 0].astype(int), v=a[:, 1].astype(int), longueur_m=a[:, 2], facteur_vitesse=a[:, 3],
        revetement=a[:, 4].astype(np.int8), origine_revetement=np.zeros(len(a), dtype=np.int8),
        way_id=a[:, 5].astype(np.int64), source="test",
    )


def _p(**reseau):
    return charger(surcharges={"reseau": reseau} if reseau else None)


def test_saison_seche_passe_par_la_piste_courte():
    r = _reseau()
    p = _p()
    assert r.distances_m([0], [2], p)[0, 0] == pytest.approx(2000)
    assert r.temps_s([0], [2], p)[0, 0] == pytest.approx(1000 / (20 / 3.6 * 1.3) + 1000 / (20 / 3.6 * 0.75 * 0.8))


def test_saison_des_pluies_contourne_le_non_revetu():
    r = _reseau()
    assert r.distances_m([0], [2], _p(saison="pluies"))[0, 0] == pytest.approx(3000)


def test_troncon_ferme_retire_du_graphe():
    r = _reseau()
    p = _p(saison="pluies", troncons_fermes=[12])
    assert r.distances_m([0], [2], p)[0, 0] == pytest.approx(2000)  # seul chemin restant, même pénalisé


def test_fermeture_totale_isole_les_noeuds():
    r = _reseau()
    p = _p(saison="pluies", fermer_non_revetu_pluies=True, troncons_fermes=[12])
    assert np.isinf(r.temps_s([0], [2], p)[0, 0])
    masque = r.composante_principale(p)
    assert masque.sum() == 2  # {0, 1} et {2, 3} : deux composantes de 2 nœuds, 4 isolé
    # L'accrochage ignore les nœuds hors composante principale.
    idx, _ = r.noeuds_proches([-1.505], [12.37], p)
    assert masque[idx[0]]


def test_matrice_plusieurs_sources_et_doublons():
    r = _reseau()
    p = _p()
    m = r.temps_s([0, 2, 0], [0, 1, 2, 3, 4], p)
    assert m.shape == (3, 5)
    assert np.allclose(m[0], m[2]) and m[0, 0] == 0
    d = r.distances_m([0, 2], [4, 0], p)
    assert d[0, 0] == pytest.approx(2300) and d[1, 1] == pytest.approx(2000)


def test_classement_revetement():
    assert classer_revetement("asphalt", "residential") == (REVETU, REVETEMENT_SOURCE_OSM)
    assert classer_revetement("dirt", "primary") == (NON_REVETU, REVETEMENT_SOURCE_OSM)
    assert classer_revetement(None, "primary") == (REVETU, REVETEMENT_DEDUIT)
    assert classer_revetement(None, "residential") == (NON_REVETU, REVETEMENT_DEDUIT)
    assert classer_revetement(["unpaved", "asphalt"], "track") == (NON_REVETU, REVETEMENT_SOURCE_OSM)


def test_troncon_le_plus_proche_d_un_clic():
    r = _reseau()
    # Clic à mi-chemin entre les nœuds 0 et 1 (voie 10), légèrement décalé.
    t = r.troncon_proche((-1.53 + -1.52) / 2, 12.3702)
    assert t["way_id"] == 10 and t["revetu"] is True and t["distance_m"] < 50
    assert t["geometrie"]["type"] == "MultiLineString" and len(t["geometrie"]["coordinates"]) == 1
    assert r.troncon_proche(-1.0, 13.0) is None  # trop loin de tout


def test_fermer_le_troncon_clique_le_retire_du_graphe():
    r = _reseau()
    t = r.troncon_proche((-1.53 + -1.52) / 2, 12.3702)
    p = _p(troncons_fermes=[t["way_id"]])
    assert r.distances_m([0], [1], p)[0, 0] > 1000  # détour obligatoire


def test_fond_de_carte_hors_ligne(tmp_path, monkeypatch):
    from app import config
    from app.geo import fond

    monkeypatch.setattr(config, "CACHE_DIR", tmp_path)
    r = _reseau()
    fc = fond.construire(r, _p())
    groupes = {f["properties"].get("groupe"): f for f in fc["features"] if f["properties"]["role"] == "route"}
    # 5 voies à double sens → 5 segments uniques (pas de doublon aller/retour).
    assert sum(f["properties"]["segments"] for f in groupes.values()) == 5
    assert any(f["properties"]["role"] == "commune" for f in fc["features"])
    assert fond.fichier(r, _p()) == fond.fichier(r, _p())  # mis en cache

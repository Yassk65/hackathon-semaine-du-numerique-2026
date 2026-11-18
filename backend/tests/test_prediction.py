from contextlib import closing
from datetime import UTC, datetime, timedelta
from time import perf_counter

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.ai import prediction as ia
from app.api.prediction import router
from app.plan.demande import Demande
from tests.test_plan import grille, params


def demande(n):
    ids = np.arange(n)
    return Demande(
        -1.53 + (ids % 50) * 0.003,
        12.35 + (ids // 50) * 0.003,
        np.ones(n) * 12,
        np.ones(n),
        np.ones(n),
        np.full(n, "test"),
        "test",
    )


@pytest.fixture
def contexte(tmp_path, monkeypatch):
    r, d, p = grille(), demande(200), params()
    monkeypatch.setattr(ia.config, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(ia, "lieux", list)
    monkeypatch.setattr(ia, "contexte", lambda *_: (r, d))
    with closing(db.connecter(":memory:")) as cx:
        yield r, d, p, cx


def observation(d, i, delta):
    date = (datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=delta)).isoformat()
    return {
        "lon": d.lon[i],
        "lat": d.lat[i],
        "volume_m3": 1,
        "cree_le": date,
        "recu_le": date,
        "origine": "synthetique",
    }


def test_historique_passe(contexte):
    r, d, p, _ = contexte
    f, pt = ia.variables_fixes(p, d, r, [])
    avant, apres = observation(d, 0, 0), observation(d, 0, 2)
    retard = {**avant, "recu_le": apres["cree_le"]}
    ref = ia.jour(avant["cree_le"]) + 1

    def variables(lignes):
        return ia.variables(p, d, f, pt, ia.evenements(p, pt, lignes), ref, None)

    x = variables([avant])
    assert x[0, 10] == 1
    np.testing.assert_array_equal(x, variables([avant, apres, retard]))


def test_repli_et_routes(contexte):
    r, d, p, cx = contexte
    app = FastAPI()
    app.state.cx = cx
    app.include_router(router)
    with TestClient(app) as client:
        rep = client.post("/api/ia/prediction/entrainer")
        assert rep.status_code == 200 and rep.json()["methode"] == "repli_densite"
        rep = client.get("/api/ia/prediction/mailles?scenario=reference")
        assert rep.status_code == 200
        assert all(f["properties"]["origine"] == "estimee" for f in rep.json()["features"])
    assert ia.expliquer(p, d, [0], cx, r)[0]["contributions"][0]["variable"] == "densite"


def test_apprentissage_et_inference(contexte, monkeypatch):
    r, d, p, cx = contexte
    lignes = [observation(d, i, j) for j in range(0, 151, 7) for i in range(0, d.n, 3)]
    monkeypatch.setattr(ia, "observations", lambda _: lignes)
    rapport = ia.entrainer(p, cx, r)
    assert rapport["methode"] == "lightgbm" and rapport["donnees_entrainement"] == "synthetiques"
    assert rapport["avertissement"]
    for validation in ("temporelle", "spatiale"):
        scores = rapport[validation]
        assert scores["lightgbm"]["auc"] > scores["densite"]["auc"]
        assert scores["lightgbm"]["brier"] < scores["densite"]["brier"]
    assert len(ia.expliquer(p, d, [0], cx, r)[0]["contributions"]) == 3
    ville = demande(5000)
    ia.predire(p, ville, cx, r)
    debut = perf_counter()
    sortie = ia.predire(p, ville, cx, r)
    assert perf_counter() - debut < 0.3
    assert sortie["proba"].shape == (5000,) and np.all(sortie["volume_m3_j"] >= 0)

"""Pont vers la plateforme : lecture des rapports, photo, renvoi des statuts."""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

from conftest import post_report, report_payload

CLE = "cle-de-test-du-pont-" + "k" * 20


@pytest.fixture
def client_pont(settings):
    return TestClient(create_app(dataclasses.replace(settings, pont_cle=CLE)))


def test_desactive_sans_cle(client):
    assert client.get("/api/pont/reports", headers={"X-Pont-Cle": CLE}).status_code == 404


def test_cle_obligatoire(client_pont):
    assert client_pont.get("/api/pont/reports").status_code == 401
    assert client_pont.get("/api/pont/reports", headers={"X-Pont-Cle": "mauvaise"}).status_code == 401


def test_lecture_sans_identite_agent(client_pont, agents, auth):
    p = report_payload()
    assert post_report(client_pont, auth(agents["alice"]), p).status_code == 201
    r = client_pont.get("/api/pont/reports", headers={"X-Pont-Cle": CLE})
    assert r.status_code == 200
    (rapport,) = r.json()["reports"]
    assert rapport["id"] == p["id"] and rapport["category"] == "depotoir_sauvage"
    assert "agent_id" not in rapport and "photo_path" not in rapport
    assert rapport["photo_disponible"] is False
    depuis = rapport["received_at"] + 1
    assert client_pont.get(f"/api/pont/reports?depuis={depuis}", headers={"X-Pont-Cle": CLE}).json()["reports"] == []
    assert client_pont.get(f"/api/pont/reports/{p['id']}/photo", headers={"X-Pont-Cle": CLE}).status_code == 404


def test_statuts_et_decision_vus_par_agent(client_pont, agents, auth):
    p = report_payload()
    entetes = auth(agents["alice"])
    post_report(client_pont, entetes, p)
    corps = {"statuts": [{"id": p["id"], "status": "confirme",
                          "decision": {"team": "Laabal 2", "decided_at": 1_700_000_000_000,
                                       "decision": "confirmer", "reason": "Vu sur place"}},
                         {"id": "11111111-1111-4111-8111-111111111111", "status": "rejete"}]}
    for _ in range(2):  # idempotent
        r = client_pont.post("/api/pont/statuts", json=corps, headers={"X-Pont-Cle": CLE})
        assert r.status_code == 200 and r.json()["mis_a_jour"] == 1
        assert r.json()["inconnus"] == ["11111111-1111-4111-8111-111111111111"]
    vu = client_pont.get("/api/reports/status", params={"ids": p["id"]}, headers=entetes)
    assert vu.status_code == 200 and "confirme" in vu.text
    mauvais = {"statuts": [{"id": p["id"], "status": "inexistant"}]}
    assert client_pont.post("/api/pont/statuts", json=mauvais, headers={"X-Pont-Cle": CLE}).status_code == 422

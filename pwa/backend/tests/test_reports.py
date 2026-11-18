from __future__ import annotations

import time
import uuid

import pytest

from conftest import DEVICE_A, DEVICE_B, OUAGA, post_report, report_payload


def count_reports(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0]


def test_creation_puis_rejeu_trois_fois_une_seule_ligne(client, conn, agents, auth):
    h = auth(agents["alice"])
    p = report_payload()
    first = post_report(client, h, p)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["duplicate"] is False and body["status"] == "recu"

    for _ in range(3):
        again = post_report(client, h, p)
        assert again.status_code == 200
        assert again.json()["duplicate"] is True
        assert again.json()["receivedAt"] == body["receivedAt"]
    assert count_reports(conn) == 1


def test_identite_issue_du_jeton_et_dates_separees(client, conn, agents, auth):
    p = report_payload()
    r = post_report(client, auth(agents["alice"], DEVICE_A), p)
    assert r.status_code == 201
    row = conn.execute("SELECT * FROM reports WHERE id = ?", (p["id"],)).fetchone()
    assert row["agent_id"] == agents["alice"]
    assert row["device_id"] == DEVICE_A
    assert row["created_at_client"] == p["createdAt"]
    assert row["received_at"] >= p["createdAt"]
    assert row["position_timestamp"] == p["positionTimestamp"]
    assert row["accuracy_m"] == 8.0


def test_meme_id_par_un_autre_agent_403(client, conn, agents, auth):
    p = report_payload()
    assert post_report(client, auth(agents["alice"]), p).status_code == 201
    r = post_report(client, auth(agents["bob"], DEVICE_B), {**p, "deviceId": DEVICE_B})
    assert r.status_code == 403
    assert conn.execute("SELECT agent_id FROM reports WHERE id = ?", (p["id"],)).fetchone()[0] == agents["alice"]
    assert count_reports(conn) == 1


def test_agent_id_falsifie_403(client, conn, agents, auth):
    p = report_payload(agentId=agents["bob"])
    r = post_report(client, auth(agents["alice"]), p)
    assert r.status_code == 403
    assert count_reports(conn) == 0


def test_agent_id_identique_au_jeton_accepte(client, agents, auth):
    p = report_payload(agentId=agents["alice"], agentName="Alice")
    assert post_report(client, auth(agents["alice"]), p).status_code == 201


def test_sans_jeton_401(client, agents):
    r = client.post("/api/reports", json=report_payload())
    assert r.status_code == 401


def test_agent_inactif_401(client, agents, auth):
    r = post_report(client, auth(agents["inactif"]), report_payload())
    assert r.status_code == 401
    assert r.json()["detail"] == "agent_desactive"


def test_idempotency_key_differente_422(client, agents, auth):
    p = report_payload()
    r = client.post("/api/reports", json=p, headers={**auth(agents["alice"]), "Idempotency-Key": str(uuid.uuid4())})
    assert r.status_code == 422


@pytest.mark.parametrize(
    "over, champ",
    [
        ({"lat": 91}, "lat"),
        ({"lon": -181}, "lon"),
        ({"category": "inconnue"}, "category"),
        ({"volumeEstimate": "enorme"}, "volumeEstimate"),
        ({"note": "x" * 501}, "note"),
        ({"createdAt": 1_000}, "createdAt"),
        ({"createdAt": int(time.time() * 1000) + 3 * 24 * 3600 * 1000}, "createdAt"),
        ({"id": "pas-un-uuid"}, "id"),
        ({"schemaVersion": 2}, "schemaVersion"),
        ({"champInconnu": 1}, "champInconnu"),
        ({"lat": None}, "payload"),  # lat sans lon
        ({"positionSource": "none"}, "payload"),  # none avec coordonnées
        ({"accuracyM": None}, "payload"),  # gps sans précision
        ({"photoSha256": "XYZ"}, "photoSha256"),
    ],
)
def test_payload_invalide_422(client, conn, agents, auth, over, champ):
    r = post_report(client, auth(agents["alice"]), report_payload(**over))
    assert r.status_code == 422, r.text
    body = r.json()
    assert any(e["field"] == champ for e in body["errors"]), body
    assert count_reports(conn) == 0


def test_sans_position_accepte_avec_drapeau(client, agents, auth):
    p = report_payload(lat=None, lon=None, accuracyM=None, positionTimestamp=None, positionSource="none", positionStatus="a_corriger")
    r = post_report(client, auth(agents["alice"]), p)
    assert r.status_code == 201, r.text
    assert "position_absente" in r.json()["flags"]


def test_hors_zone_drapeau(client, agents, auth):
    p = report_payload(lat=48.8566, lon=2.3522)  # Paris
    r = post_report(client, auth(agents["alice"]), p)
    assert r.status_code == 201
    assert "hors_zone" in r.json()["flags"]


def test_precision_faible_drapeau(client, agents, auth):
    r = post_report(client, auth(agents["alice"]), report_payload(accuracyM=80, positionStatus="imprecise"))
    assert "precision_faible" in r.json()["flags"]
    r2 = post_report(client, auth(agents["alice"]), report_payload(lat=12.40, accuracyM=5))
    assert r2.json()["flags"] == []


def test_doublon_probable(client, agents, auth):
    first = post_report(client, auth(agents["alice"]), report_payload())
    assert first.json()["flags"] == []
    # ~15 m plus au nord, même catégorie, autre agent
    near = report_payload(lat=OUAGA[0] + 0.000135, deviceId=DEVICE_B)
    r = post_report(client, auth(agents["bob"], DEVICE_B), near)
    assert "doublon_probable" in r.json()["flags"]
    # Autre catégorie : pas de doublon
    other = report_payload(lat=OUAGA[0] + 0.000135, category="bac_plein")
    assert "doublon_probable" not in post_report(client, auth(agents["alice"]), other).json()["flags"]
    # À ~100 m : pas de doublon
    far = report_payload(lat=OUAGA[0] + 0.0009)
    assert "doublon_probable" not in post_report(client, auth(agents["alice"]), far).json()["flags"]


def test_appareil_different_drapeau(client, agents, auth):
    r = post_report(client, auth(agents["alice"], DEVICE_A), report_payload(deviceId=DEVICE_B))
    assert r.status_code == 201
    assert "appareil_different" in r.json()["flags"]

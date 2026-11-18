from __future__ import annotations

import uuid

from conftest import DEVICE_B, post_report, report_payload


def test_statuts_de_l_agent_authentifie_uniquement(client, conn, agents, auth):
    mine = report_payload()
    theirs = report_payload(deviceId=DEVICE_B)
    assert post_report(client, auth(agents["alice"]), mine).status_code == 201
    assert post_report(client, auth(agents["bob"], DEVICE_B), theirs).status_code == 201
    conn.execute("UPDATE reports SET status = 'confirme' WHERE id = ?", (mine["id"],))

    unknown = str(uuid.uuid4())
    r = client.get(f"/api/reports/status?ids={mine['id']},{theirs['id']},{unknown}", headers=auth(agents["alice"]))
    assert r.status_code == 200
    reports = r.json()["reports"]
    assert [x["id"] for x in reports] == [mine["id"]]
    assert reports[0]["status"] == "confirme"
    assert reports[0]["photoReceived"] is False


def test_statuts_ids_invalides(client, agents, auth):
    r = client.get("/api/reports/status?ids=abc", headers=auth(agents["alice"]))
    assert r.status_code == 422


def test_statuts_sans_jeton(client):
    assert client.get(f"/api/reports/status?ids={uuid.uuid4()}").status_code == 401

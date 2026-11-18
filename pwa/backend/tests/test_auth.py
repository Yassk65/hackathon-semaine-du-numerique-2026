from __future__ import annotations

from app.agents import set_active
from app.security import decode_access_token
from conftest import DEVICE_A, DEVICE_B, PASSWORD, post_report, report_payload


def login(client, username="alice", password=PASSWORD, device=DEVICE_A):
    return client.post("/api/auth/login", json={"username": username, "password": password, "deviceId": device})


def refresh(client, token, device=DEVICE_A):
    return client.post("/api/auth/refresh", json={"refreshToken": token, "deviceId": device})


def test_login_correct(client, conn, agents, settings):
    r = login(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["agentId"] == agents["alice"]
    assert body["displayName"] == "Alice Ouédraogo"
    assert body["role"] == "agent"
    assert body["accessExpiresAt"] - body["serverTime"] <= 900_000 + 1000
    assert body["refreshExpiresAt"] - body["serverTime"] == 30 * 24 * 3600 * 1000
    claims = decode_access_token(settings.jwt_secret, body["accessToken"])
    assert claims.agent_id == agents["alice"] and claims.device_id == DEVICE_A
    # Appareil enregistré, refresh token stocké haché
    assert conn.execute("SELECT COUNT(*) FROM devices WHERE id = ? AND agent_id = ?", (DEVICE_A, agents["alice"])).fetchone()[0] == 1
    stored = conn.execute("SELECT token_hash FROM refresh_tokens").fetchone()[0]
    assert stored != body["refreshToken"] and len(stored) == 64
    # Le hash du mot de passe est Argon2id
    assert conn.execute("SELECT password_hash FROM agents WHERE username='alice'").fetchone()[0].startswith("$argon2id$")


def test_login_insensible_a_la_casse_de_l_identifiant(client, agents):
    assert login(client, username="  ALICE ").status_code == 200


def test_login_incorrect(client, agents):
    assert login(client, password="mauvais").status_code == 401
    assert login(client, username="personne").status_code == 401


def test_login_agent_inactif(client, agents):
    r = login(client, username="inactif")
    assert r.status_code == 403
    assert r.json()["detail"] == "agent_desactive"
    # Mauvais mot de passe sur un compte inactif : 401 (ne révèle pas l'état du compte)
    assert login(client, username="inactif", password="mauvais").status_code == 401


def test_login_payload_invalide(client, agents):
    r = client.post("/api/auth/login", json={"username": "alice", "password": PASSWORD, "deviceId": "x"})
    assert r.status_code == 422


def test_limitation_de_debit_par_identifiant(client, agents, app):
    for _ in range(app.state.settings.login_user_fail_limit):
        assert login(client, password="mauvais").status_code == 401
    r = login(client)  # même le bon mot de passe est bloqué
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    # Un autre identifiant n'est pas bloqué
    assert login(client, username="bob").status_code == 200


def test_limitation_de_debit_par_ip(client, agents, app):
    app.state.login_limiter.ip_limit = 3
    for _ in range(3):
        login(client, username="bob")
    assert login(client, username="alice").status_code == 429


def test_refresh_avec_rotation(client, agents):
    first = login(client).json()
    r = refresh(client, first["refreshToken"])
    assert r.status_code == 200, r.text
    second = r.json()
    assert second["refreshToken"] != first["refreshToken"]
    assert second["accessToken"] != first["accessToken"]
    # Le nouveau refresh fonctionne
    third = refresh(client, second["refreshToken"])
    assert third.status_code == 200


def test_refresh_rejoue_dans_le_delai_de_grace_puis_vol_detecte(client, conn, agents):
    first = login(client).json()
    refresh(client, first["refreshToken"])  # réponse « perdue » côté client
    # Rejeu immédiat de l'ancien jeton -> nouvelle rotation au lieu d'une déconnexion
    replay = refresh(client, first["refreshToken"])
    assert replay.status_code == 200
    fourth = refresh(client, replay.json()["refreshToken"])
    assert fourth.status_code == 200
    # Hors délai de grâce : vol présumé, toute la famille de l'appareil est révoquée
    conn.execute("UPDATE refresh_tokens SET revoked_at = revoked_at - 600000 WHERE revoked_at IS NOT NULL")
    r = refresh(client, first["refreshToken"])
    assert r.status_code == 401
    assert r.json()["detail"] == "refresh_revoque"
    assert conn.execute("SELECT COUNT(*) FROM refresh_tokens WHERE revoked_at IS NULL").fetchone()[0] == 0
    assert refresh(client, fourth.json()["refreshToken"]).status_code == 401


def test_refresh_mauvais_appareil(client, agents):
    tokens = login(client).json()
    assert refresh(client, tokens["refreshToken"], device=DEVICE_B).status_code == 401


def test_refresh_jeton_inconnu(client, agents):
    assert refresh(client, "x" * 43).status_code == 401


def test_refresh_expire(client, conn, agents):
    tokens = login(client).json()
    conn.execute("UPDATE refresh_tokens SET expires_at = 0")
    r = refresh(client, tokens["refreshToken"])
    assert r.status_code == 401 and r.json()["detail"] == "refresh_expire"


def test_refresh_agent_desactive(client, conn, agents):
    tokens = login(client).json()
    set_active(conn, "alice", False)
    r = refresh(client, tokens["refreshToken"])
    assert r.status_code == 401
    # Le jeton d'accès encore valide est lui aussi refusé
    h = {"Authorization": f"Bearer {tokens['accessToken']}"}
    r2 = post_report(client, h, report_payload())
    assert r2.status_code == 401 and r2.json()["detail"] == "agent_desactive"


def test_jeton_falsifie_refuse(client, agents):
    tokens = login(client).json()
    forged = tokens["accessToken"][:-4] + "AAAA"
    r = post_report(client, {"Authorization": f"Bearer {forged}"}, report_payload())
    assert r.status_code == 401


def test_parcours_login_puis_rapport(client, conn, agents):
    tokens = login(client).json()
    p = report_payload()
    r = post_report(client, {"Authorization": f"Bearer {tokens['accessToken']}"}, p)
    assert r.status_code == 201
    assert r.json()["agentId"] == agents["alice"]
    assert r.json()["deviceId"] == DEVICE_A

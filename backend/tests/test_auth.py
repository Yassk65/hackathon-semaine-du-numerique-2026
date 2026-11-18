"""Authentification et rôles de la plateforme (l'authentification est ACTIVÉE dans ces tests)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.main import create_app
from tests.conftest import MAINTENANT

MDP = "un-mot-de-passe-solide"


@pytest.fixture
def client(tmp_path, params):
    app = create_app(chemin_db=tmp_path / "a.sqlite", params=params, maintenant=lambda: MAINTENANT,
                     dossier_photos=tmp_path / "ph", auth=True)
    cx = app.state.cx
    for identifiant, role in (("admin", "admin"), ("mairie", "mairie"), ("laabal", "laabal"), ("jury", "lecture")):
        auth.creer(cx, identifiant, identifiant.title(), role, MDP)
    with TestClient(app) as c:
        yield c


def _entete(c: TestClient, identifiant: str) -> dict:
    r = c.post("/api/auth/connexion", json={"identifiant": identifiant, "mot_de_passe": MDP})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['jeton']}"}


def _signalement() -> dict:
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-1.52, 12.37]},
            "properties": {"schema_version": 1, "id": str(uuid.uuid4()), "cree_le": "2026-11-18T11:00:00Z",
                           "appareil": str(uuid.uuid4()), "type_depot": "menager", "volume": "sac",
                           "precision_m": 10}}


def test_hachage():
    h = auth.hacher(MDP)
    assert h.startswith("scrypt$") and MDP not in h
    assert auth.verifier(MDP, h) and not auth.verifier("autre-mot-de-passe", h)
    assert auth.hacher(MDP) != h  # sel aléatoire


def test_routes_publiques_sans_compte(client):
    assert client.get("/api/sante").status_code == 200
    assert client.get("/api/terrain/config").status_code == 200
    f = _signalement()
    assert client.post("/api/signalements", json=f).status_code == 201  # contrat PWA ouvert
    assert client.get(f"/api/signalements/{f['properties']['id']}").status_code == 200
    assert client.get("/api/export/signalements_verifies.geojson").status_code == 200


def test_routes_protegees_sans_compte(client):
    for methode, chemin in (("GET", "/api/carte/signalements"), ("GET", "/api/laabal/file"),
                            ("POST", "/api/plan/calculer"), ("GET", "/api/utilisateurs"),
                            ("GET", "/api/rejets-techniques")):
        r = client.request(methode, chemin, json={})
        assert r.status_code == 401, (chemin, r.status_code)
    r = client.get("/api/carte/signalements", headers={"Authorization": "Bearer faux-jeton"})
    assert r.status_code == 401


def test_roles(client):
    f = _signalement()
    client.post("/api/signalements", json=f)
    sid = f["properties"]["id"]
    decision = {"decision": "confirmer", "motif": "Vu sur place", "equipe": "Laabal 1"}
    jury, laabal, mairie, admin = (_entete(client, i) for i in ("jury", "laabal", "mairie", "admin"))

    assert client.get("/api/carte/signalements", headers=jury).status_code == 200  # lecture
    r = client.post(f"/api/signalements/{sid}/decision", json=decision, headers=jury)
    assert r.status_code == 403 and "laabal" in r.json()["detail"]
    assert client.post(f"/api/signalements/{sid}/decision", json=decision, headers=mairie).status_code == 403
    assert client.post(f"/api/signalements/{sid}/decision", json=decision, headers=laabal).status_code == 200
    # Recalcul du plan : mairie / admin seulement (on ne vérifie que l'autorisation, pas le calcul).
    assert client.post("/api/plan/calculer", json={"scenario": "inconnu"}, headers=laabal).status_code == 403
    assert client.post("/api/plan/calculer", json={"scenario": "inconnu"}, headers=mairie).status_code == 422
    # Gestion des comptes : admin seulement ; le mot de passe n'est jamais renvoyé.
    assert client.get("/api/utilisateurs", headers=mairie).status_code == 403
    comptes = client.get("/api/utilisateurs", headers=admin).json()
    assert {c["identifiant"] for c in comptes} >= {"admin", "jury"} and all("hash_mdp" not in c for c in comptes)


def test_refus_par_defaut_pour_route_non_prevue():
    assert auth.roles_autorises("DELETE", "/api/plans/3") == {"admin"}
    assert auth.roles_autorises("POST", "/api/route-inventee") == {"admin"}
    assert "lecture" in auth.roles_autorises("GET", "/api/plan/dernier")


def test_moi_et_deconnexion(client):
    h = _entete(client, "mairie")
    assert client.get("/api/auth/moi", headers=h).json()["role"] == "mairie"
    assert client.post("/api/auth/deconnexion", headers=h).status_code == 204
    assert client.get("/api/auth/moi", headers=h).status_code == 401  # jeton révoqué


def test_mauvais_mot_de_passe_et_blocage(client):
    for _ in range(auth.ECHECS_MAX):
        r = client.post("/api/auth/connexion", json={"identifiant": "jury", "mot_de_passe": "faux"})
        assert r.status_code == 401
    r = client.post("/api/auth/connexion", json={"identifiant": "jury", "mot_de_passe": MDP})
    assert r.status_code == 429  # même le bon mot de passe est refusé pendant le blocage


def test_gestion_des_comptes(client):
    admin = _entete(client, "admin")
    r = client.post("/api/utilisateurs", headers=admin,
                    json={"identifiant": "awa", "nom": "Awa", "role": "laabal", "mot_de_passe": "court"})
    assert r.status_code == 422  # mot de passe trop court
    r = client.post("/api/utilisateurs", headers=admin,
                    json={"identifiant": "awa", "nom": "Awa", "role": "laabal", "mot_de_passe": MDP})
    assert r.status_code == 201
    h = _entete(client, "awa")
    # Désactivation : les sessions en cours sont révoquées.
    assert client.patch(f"/api/utilisateurs/{r.json()['id']}", headers=admin, json={"actif": False}).status_code == 200
    assert client.get("/api/auth/moi", headers=h).status_code == 401
    # Le dernier administrateur ne peut pas être rétrogradé.
    moi = client.get("/api/auth/moi", headers=admin).json()
    r = client.patch(f"/api/utilisateurs/{moi['id']}", headers=admin, json={"role": "lecture"})
    assert r.status_code == 422 and "dernier administrateur" in r.json()["detail"]


def test_session_expiree(tmp_path):
    cx = db.connecter(tmp_path / "s.sqlite")
    auth.initialiser(cx)
    auth.creer(cx, "agent", "Agent", "lecture", MDP)
    jeton, _, _ = auth.connexion(cx, "agent", MDP, maintenant=datetime.now(UTC) - timedelta(hours=13))
    assert auth.utilisateur_du_jeton(cx, jeton) is None


def test_comptes_demo(tmp_path):
    cx = db.connecter(tmp_path / "d.sqlite")
    auth.initialiser(cx)
    comptes = auth.comptes_demo(cx)
    assert {r for _, r, _ in comptes} == set(auth.ROLES)
    ident, _, mdp = comptes[0]
    assert auth.connexion(cx, ident, mdp) is not None
    nouveaux = auth.comptes_demo(cx)  # relancer régénère les mots de passe
    assert auth.connexion(cx, ident, mdp) is None and nouveaux[0][2] != mdp

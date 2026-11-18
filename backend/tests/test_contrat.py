"""Le contrat PWA ↔ API (docs/CONTRAT_PWA_API.md) est respecté."""

from __future__ import annotations

import hashlib
import io
import json
import uuid
from copy import deepcopy

from app import config
from app.ingest.export_schema import SORTIES
from app.synth.generate import pieges, signalements_synthetiques
from tests.conftest import MAINTENANT

EXEMPLES = config.ROOT / "docs" / "contrat" / "exemples"


def _valide(**props):
    p = {
        "schema_version": 1, "id": str(uuid.uuid4()), "cree_le": "2026-11-18T11:00:00Z",
        "appareil": str(uuid.uuid4()), "type_depot": "menager", "volume": "sac", "precision_m": 10,
    }
    p.update(props)
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-1.52, 12.37]}, "properties": p}


def test_json_schema_exportes_a_jour():
    for nom, modele in SORTIES.items():
        fichier = json.loads((config.ROOT / "docs" / "contrat" / nom).read_text(encoding="utf-8"))
        attendu = modele.model_json_schema()
        attendu["$schema"] = fichier["$schema"]
        assert fichier == attendu, f"docs/contrat/{nom} obsolète : lancer `python -m app.ingest.export_schema`"


def test_exemples_du_contrat_acceptes(client):
    for nom in ("signalement_complet.json", "signalement_sans_photo.json"):
        f = json.loads((EXEMPLES / nom).read_text(encoding="utf-8"))
        r = client.post("/api/signalements", json=f)
        assert r.status_code == 201, r.text
        assert r.json()["statut"] == "a_verifier"


def test_config_terrain(client):
    c = client.get("/api/terrain/config").json()
    assert c["schema_version"] == 1 and c["volumes"]["brouette"] == 0.3 and len(c["bbox"]) == 4


def test_tous_les_pieges(client, params):
    for i, cas in enumerate(pieges(params, MAINTENANT)):
        r = client.post("/api/signalements", json=cas["feature"])
        att = cas["attendu"]
        assert r.status_code == att["http"], f"{i} {cas['nom']}: {r.status_code} {r.text}"
        corps = r.json()
        if "statut" in att:
            assert corps["statut"] == att["statut"], f"{cas['nom']}: {corps}"
        if "motif" in att:
            codes = [m["code"] for m in corps.get("motifs", [])] + [corps.get("code")]
            assert att["motif"] in codes, f"{cas['nom']}: {corps}"
    # Les 422 sont journalisés, rien de non valide n'est stocké.
    assert len(client.get("/api/rejets-techniques").json()) >= 7
    # Aucun piège n'est confirmé automatiquement.
    statuts = {f["properties"]["statut"] for f in client.get("/api/carte/signalements").json()["features"]}
    assert "confirme" not in statuts


def test_renvoi_identique_ne_cree_pas_de_doublon(client):
    f = _valide()
    assert client.post("/api/signalements", json=f).status_code == 201
    r = client.post("/api/signalements", json=f)
    assert r.status_code == 200 and r.json()["deja_recu"] is True
    assert len(client.get("/api/carte/signalements").json()["features"]) == 1


def test_lot_partiellement_invalide(client):
    lot = {"type": "FeatureCollection", "features": [_valide(), {"type": "Feature"}, _valide()]}
    r = client.post("/api/signalements/lot", json=lot)
    assert r.status_code == 200
    assert [x["http"] for x in r.json()["resultats"]] == [201, 422, 201]


def test_corps_illisible(client):
    r = client.post("/api/signalements", content=b"{pas du json", headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["code"] == "CHAMP_INVALIDE"


def _jpeg(exif: bool = False) -> bytes:
    """Petit JPEG valide (sans dépendance d'image) : SOI + éventuel APP1 Exif + données factices + EOI."""
    corps = b"\xff\xd8\xff\xdb" + bytes(64)
    if exif:
        corps = b"\xff\xd8\xff\xe1\x00\x10Exif\x00\x00" + bytes(8) + corps[2:]
    return corps + b"\xff\xd9"


def _avec_photo(octets: bytes):
    return _valide(photo={"sha256": hashlib.sha256(octets).hexdigest(), "largeur": 10, "hauteur": 10,
                          "octets": len(octets),
                          "floutage": {"detection_ok": True, "visages": 0, "plaques": 0, "zones_manuelles": 0}})


def test_cycle_photo(client):
    octets = _jpeg()
    f = _avec_photo(octets)
    id_ = f["properties"]["id"]
    assert client.put(f"/api/signalements/{id_}/photo", content=octets,
                      headers={"content-type": "image/jpeg"}).status_code == 404
    r = client.post("/api/signalements", json=f)
    assert r.json()["photo_attendue"] is True
    h = {"content-type": "image/jpeg"}
    assert client.put(f"/api/signalements/{id_}/photo", content=b"autre" + octets, headers=h).status_code == 415
    assert client.put(f"/api/signalements/{id_}/photo", content=octets[:-2] + b"\x00\xff\xd9",
                      headers=h).status_code == 409
    assert client.put(f"/api/signalements/{id_}/photo", content=octets, headers={"content-type": "image/png"}
                      ).status_code == 415
    assert client.put(f"/api/signalements/{id_}/photo", content=octets, headers=h).status_code == 204
    assert client.put(f"/api/signalements/{id_}/photo", content=octets, headers=h).status_code == 204  # idempotent
    photo = client.get(f"/api/signalements/{id_}/photo")
    assert photo.status_code == 200 and photo.headers["content-type"] == "image/jpeg"
    assert photo.content == octets
    assert client.get("/api/signalements/inconnu/photo").status_code == 404
    assert client.get(f"/api/signalements/{id_}").json()["photo_attendue"] is False


def test_photo_avec_exif_refusee(client):
    octets = _jpeg(exif=True)
    f = _avec_photo(octets)
    client.post("/api/signalements", json=f)
    r = client.put(f"/api/signalements/{f['properties']['id']}/photo", content=octets,
                   headers={"content-type": "image/jpeg"})
    assert r.status_code == 422 and "EXIF" in r.json()["message"]


def test_photo_repetee_signalee(client):
    octets = _jpeg()
    a, b = _avec_photo(octets), _avec_photo(octets)
    b["geometry"]["coordinates"] = [-1.50, 12.39]
    for f in (a, b):
        client.post("/api/signalements", json=f)
        client.put(f"/api/signalements/{f['properties']['id']}/photo", content=octets,
                   headers={"content-type": "image/jpeg"})
    motifs = [m["code"] for m in client.get(f"/api/signalements/{b['properties']['id']}").json()["motifs"]]
    assert "PHOTO_REPETEE" in motifs


def test_decisions_laabal(client):
    a, b = _valide(), _valide()
    for f in (a, b):
        client.post("/api/signalements", json=f)
    ida, idb = a["properties"]["id"], b["properties"]["id"]
    r = client.post(f"/api/signalements/{ida}/decision", json={"decision": "confirmer", "motif": "Vu sur place",
                                                               "equipe": "Laabal 2"})
    assert r.status_code == 200 and r.json()["statut"] == "confirme"
    # transition interdite
    assert client.post(f"/api/signalements/{ida}/decision",
                       json={"decision": "confirmer", "motif": "encore", "equipe": "L"}).status_code == 409
    # fusion sans cible
    assert client.post(f"/api/signalements/{idb}/decision",
                       json={"decision": "fusionner", "motif": "même tas", "equipe": "L"}).status_code == 422
    r = client.post(f"/api/signalements/{idb}/decision",
                    json={"decision": "fusionner", "motif": "même tas", "equipe": "L", "cible_id": ida})
    assert r.json()["statut"] == "fusionne"
    assert len(client.get(f"/api/signalements/{ida}/historique").json()) == 1
    assert client.get("/api/laabal/file").json() == []


def test_import_geojson_robuste(client, params):
    fc = signalements_synthetiques(params, n=50, maintenant=MAINTENANT)
    fc["features"].append({"type": "Feature", "geometry": None, "properties": {}})
    r = client.post("/api/import", content=json.dumps(fc), params={"source": "synth.geojson"})
    corps = r.json()
    assert r.status_code == 200 and corps["total"] == 51
    assert corps["bilan"].get("CHAMP_INVALIDE", 0) + corps["bilan"].get("GEOMETRIE_INVALIDE", 0) == 1
    r = client.post("/api/import", content=b"\x00\x01 pas du json")
    assert r.status_code == 200 and r.json()["lisible"] is False


def test_synthetique_deterministe_et_etiquete(params):
    a = signalements_synthetiques(params, n=30, maintenant=MAINTENANT)
    b = signalements_synthetiques(params, n=30, maintenant=MAINTENANT)
    assert a == b
    assert all(f["properties"]["origine"] == "synthetique" for f in a["features"])


def test_pieges_ne_modifient_pas_les_entrees(params):
    cas = pieges(params, MAINTENANT)
    copie = deepcopy(cas)
    assert cas == copie and io

import json
from contextlib import closing
from xml.etree import ElementTree as ET

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.api import exports
from app.export.ouvert import collection, document_osm


@pytest.fixture
def connexion(tmp_path):
    with closing(db.connecter(tmp_path / "x.sqlite")) as cx:
        for origine in ["terrain", "synthetique", "estimee"]:
            for statut in ["confirme", "fusionne", "rejete", "recu", "a_verifier"]:
                identifiant = origine + "-" + statut
                cx.execute("""INSERT INTO signalements
                    (id,empreinte,feature_json,lon,lat,cree_le,recu_le,appareil,equipe,type_depot,volume,
                     volume_m3,precision_m,origine,canal,statut,photo_sha256)
                    VALUES (?, 'empreinte', 'commentaire privé', -1.1234567,12.3456789,'2026-11-10T12:00:00Z',
                    '2026-11-10','appareil secret','équipe privée','menager','sac',0.05,10,?,'pwa',?,'photo privée')
                """, (identifiant, origine, statut))
                if statut == "confirme":
                    for jour in ["2026-11-11", "2026-11-12"]:
                        cx.execute("""INSERT INTO decisions(signalement_id,decision,motif,equipe,decide_le)
                                      VALUES (?,'confirmer','motif privé','équipe privée',?)""", (identifiant, jour))
        yield cx


def test_jeux(connexion):
    verifies = collection(connexion, licence="CC-BY-4.0")
    assert verifies["metadata"]["licence"] == "CC-BY-4.0"
    assert verifies["metadata"]["nombre"] == 1
    point, = verifies["features"]
    assert point["geometry"]["coordinates"] == [-1.12346, 12.34568]
    assert point["properties"] == {
        "id": "terrain-confirme", "date": "2026-11-10", "type_depot": "menager", "volume": "sac",
        "volume_m3": 0.05, "statut": "confirme", "origine": "terrain", "confirme_le": "2026-11-12",
        "signalements_rattaches": 0,
    }
    fictifs = collection(connexion, synthetique=True)
    assert fictifs["metadata"]["nombre"] == 5
    assert all(f["properties"]["origine"] == "synthetique" for f in fictifs["features"])
    contenu = json.dumps([verifies, fictifs], ensure_ascii=False)
    for prive in ["appareil", "equipe", "équipe privée", "commentaire", "photo", "motif privé", "chemin"]:
        assert prive not in contenu


def test_xml(connexion):
    jeu = collection(connexion)
    jeu["features"][0]["properties"]["type_depot"] = 'type <&>"'
    racine = ET.fromstring(document_osm(jeu))
    noeud, = racine.findall("node")
    assert racine.attrib["version"] == "0.6" and noeud.attrib["id"] == "-1"
    tags = {t.attrib["k"]: t.attrib["v"] for t in noeud}
    assert tags["fixme"] and 'type <&>"' in tags["note"]


def test_routes(connexion):
    app = FastAPI()
    app.state.cx = connexion
    app.include_router(exports.router)
    with TestClient(app) as client:
        for fichier in ["signalements_verifies.geojson", "signalements_synthetiques.geojson", "osm_a_examiner.osm"]:
            r = client.get("/api/export/" + fichier)
            assert r.status_code == 200
            if fichier.endswith(".osm"):
                assert r.headers["content-type"] == "application/xml"
                assert r.headers["content-disposition"].startswith("attachment")
                assert len(ET.fromstring(r.content).findall("node")) == 1
            else:
                assert r.headers["content-type"] == "application/geo+json"
                assert r.json()["type"] == "FeatureCollection"

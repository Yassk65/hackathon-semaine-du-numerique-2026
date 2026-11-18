"""Jeu GeoJSON ouvert complet : contenu, confidentialité, validation, datapackage, zip."""

import io
import json
import zipfile
from contextlib import closing

import numpy as np
import pytest
from shapely.geometry import box, mapping

from app import db
from app.export import jeu
from app.params.loader import charger
from app.plan.demande import Demande

BBOX = (-1.53, 12.36, -1.51, 12.38)


@pytest.fixture
def cx(tmp_path):
    with closing(db.connecter(tmp_path / "x.sqlite")) as c:
        c.execute("""INSERT INTO signalements
            (id,empreinte,feature_json,lon,lat,cree_le,recu_le,appareil,equipe,type_depot,volume,
             volume_m3,precision_m,origine,canal,statut,photo_sha256)
            VALUES ('t1','e','commentaire privé',-1.52,12.37,'2026-11-10T12:00:00Z','2026-11-10','appareil secret',
                    'équipe privée','menager','sac',0.05,10,'terrain','pwa','confirme','photo')""")
        # Piège synthétique rejeté : latitude et longitude inversées (hors commune).
        c.execute("""INSERT INTO signalements
            (id,empreinte,feature_json,lon,lat,cree_le,recu_le,appareil,equipe,type_depot,volume,
             volume_m3,precision_m,origine,canal,statut,photo_sha256)
            VALUES ('s1','e','{}',12.37,-1.52,'2026-11-10T12:00:00Z','2026-11-10','a',NULL,'menager','sac',0.05,10,
                    'synthetique','import_geojson','rejete',NULL)""")
        yield c


PLAN = {
    "id": 7, "scenario": "reference",
    "points": [{"id": "P1", "lon": -1.52, "lat": 12.37, "jour": 0, "volume_m3_j": 3.2, "population": 1200,
                "distance_moy_m": 310, "remplissage": 0.21, "charge_t": 2.6, "existant": False, "nouveau": True,
                "zone": "Essai", "origine": "estimee"}],
    "jours": [{"jour": 0, "solveur": "ortools", "tournees": [{
        "camion": "BT-01", "type": "benne_tasseuse", "capacite_t": 8, "duree_h": 3.5, "charge_t": 2.6, "voyages": 1,
        "km": 21.4, "cout_fcfa": 79000,
        "arrets": [{"type": "depot"}, {"type": "point", "nom": "P1"}, {"type": "decharge"}],
        "geometrie": [[-1.52, 12.365], [-1.52, 12.37], [-1.515, 12.375]]}]}],
    "non_servis": [{"type": "mailles", "zone": "Essai", "population": 40, "volume_m3_j": 0.1, "lon": -1.512,
                    "lat": 12.379, "raison": "Hors de portée des charrettes"}],
}


@pytest.fixture
def demande():
    return Demande(np.array([-1.52, -1.515]), np.array([12.37, 12.372]), np.array([1200.0, 40.0]),
                   np.array([1.8, 0.06]), np.array([0.7, 0.02]), np.array(["Essai", "Essai"], dtype=object),
                   "open_buildings", nb_batiments=np.array([150, 4]), surface_batie_m2=np.array([18000.0, 400.0]),
                   source_bati={"jeu": "Google Open Buildings v3", "confiance_min": 0.7})


@pytest.fixture
def zones():
    return {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": mapping(box(*BBOX)),
                                                       "properties": {"id": "Z1", "nom": "Essai",
                                                                      "origine": "synthetique"}}]}


@pytest.fixture
def jeux(cx, demande, zones):
    return jeu.construire(cx, PLAN, charger(), demande, box(*BBOX), zones)


def test_contenu(jeux):
    assert set(jeux) == set(jeu.FICHIERS)
    assert jeux["points_regroupement.geojson"]["features"][0]["properties"]["statut"] == "nouveau"
    t, = jeux["tournees.geojson"]["features"]
    assert t["geometry"]["type"] == "LineString" and t["properties"]["points_visites"] == ["P1"]
    m = jeux["demande_mailles.geojson"]["features"]
    assert len(m) == 2 and m[0]["properties"]["batiments"] == 150
    anneau = m[0]["geometry"]["coordinates"][0]
    assert anneau[0] == anneau[-1] and len(anneau) == 5
    z, = jeux["arrondissements.geojson"]["features"]
    assert z["properties"]["population_estimee"] == 1240 and z["properties"]["origine_limites"] == "synthetique"
    assert "SYNTHÉTIQUE" in jeux["arrondissements.geojson"]["metadata"]["avertissement"]
    assert jeux["signalements_verifies.geojson"]["metadata"]["nombre"] == 1
    synth = jeux["signalements_synthetiques.geojson"]
    assert synth["features"] == [] and synth["metadata"]["ecartes_hors_commune"] == 1


def test_confidentialite_et_validation(jeux):
    texte = json.dumps(jeux, ensure_ascii=False)
    for prive in ["appareil secret", "équipe privée", "commentaire privé"]:
        assert prive not in texte
    paquet = jeu.datapackage(jeux)
    assert jeu.valider(jeux, charger().zone.bbox, paquet) == []
    noms = {r["path"] for r in paquet["resources"]}
    assert noms == set(jeu.FICHIERS)
    champs = {f["name"]: f for f in paquet["resources"][2]["schema"]["fields"]}
    assert champs["volume_m3_j"]["unit"] == "m³/jour"


def test_validation_detecte_les_erreurs(jeux):
    mauvais = json.loads(json.dumps(jeux))
    mauvais["points_regroupement.geojson"]["features"][0]["properties"]["appareil"] = "x"
    mauvais["tournees.geojson"]["features"][0]["geometry"]["coordinates"][0] = [10.0, 45.0]
    mauvais["demande_mailles.geojson"]["features"][0]["geometry"] = {"type": "Point", "coordinates": [-1.52, 12.37]}
    erreurs = jeu.valider(mauvais, charger().zone.bbox, jeu.datapackage(jeux))
    texte = " ".join(erreurs)
    assert "interdit" in texte and "hors de la commune" in texte and "géométrie Point" in texte


def test_zip(jeux, demande):
    paquet = jeu.datapackage(jeux)
    contenu = jeu.zip_jeu(jeux, paquet, jeu.lisezmoi(jeux, PLAN, demande), b"<osm/>")
    noms = set(zipfile.ZipFile(io.BytesIO(contenu)).namelist())
    assert noms == set(jeu.FICHIERS) | {"datapackage.json", "LISEZMOI.md", "export_osm_a_examiner.osm"}

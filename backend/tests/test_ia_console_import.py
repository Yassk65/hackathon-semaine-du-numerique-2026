"""Console d'événements en langage naturel et import intelligent (sans Claude : règles locales, hors ligne)."""

from __future__ import annotations

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.ai.console import Actions, Incident, ImpactMeteo, SignalDechets, regles, resoudre
from app.ai.import_intelligent import _coordonnees_texte, importer, lire
from app.main import create_app
from app.params.loader import charger


@pytest.fixture(autouse=True)
def sans_claude(monkeypatch):
    monkeypatch.setenv("OUAGA_IA_LLM", "0")  # tests déterministes, hors ligne


# ---------------------------------------------------------------------------------------------- console

def test_regles_exemple_de_la_specification():
    a = regles("Il pleut très fort sur le secteur 15, le camion #3 est en panne et 50 m³ de déchets sont signalés "
               "près du marché")
    assert a.weather_impact and a.weather_impact.condition == "heavy_rain" and a.weather_impact.speed_factor == 0.4
    assert a.weather_impact.sector.lower() == "secteur 15"
    assert [(i.type, i.truck_id) for i in a.incidents] == [("truck_failure", "CAM-03")]
    assert [(s.location_name, s.volume_m3) for s in a.waste_signals] == [("marché", 50.0)]


def test_regles_dates_nombres_et_unites():
    a = regles("Orage sur Tampouy pendant 4 jours ; trois camions en panne au jour 12 ; 2 tonnes d'ordures devant "
               "le marché de Cissin")
    assert a.weather_impact.sector == "Tampouy" and a.weather_impact.duration_days == 4
    assert a.incidents[0].count == 3 and a.incidents[0].start_day == 12
    assert a.waste_signals[0].volume_m3 == 5.0 and "Cissin" in a.waste_signals[0].location_name
    assert regles("bonjour").unrecognized == ["bonjour"]


def test_resolution_en_evenements_executables():
    p = charger()
    plan = {"points": [{"id": "P1", "lon": -1.52, "lat": 12.37, "zone": "Baskuy"}]}
    actions = Actions(weather_impact=ImpactMeteo(sector="Baskuy", condition="heavy_rain", speed_factor=0.4),
                      incidents=[Incident(type="truck_failure", truck_id="CAM-03"),
                                 Incident(type="truck_failure", truck_id="CAM-99")],
                      waste_signals=[SignalDechets(location_name="nulle part du tout", volume_m3=3)])
    r = resoudre(actions, p, plan, None, jour_defaut=5, horizon=30)
    types = [e.type for e in r.evenements]
    assert types == ["pluies", "panne", "panne"]
    assert r.evenements[0].secteur == "Baskuy" and r.evenements[0].jour == 5 and r.evenements[0].fin == 7
    assert r.evenements[1].camions_ids == ["benne_tasseuse-03"]
    assert r.evenements[2].camions == 1  # identifiant inconnu : un camion au hasard, signalé
    assert any("CAM-99" in a for a in r.avertissements) and any("introuvable" in a for a in r.avertissements)


def test_api_console(tmp_path):
    app = create_app(chemin_db=tmp_path / "c.sqlite", auth=False)
    with TestClient(app) as c:
        r = c.post("/api/ia/console", json={"texte": "Le camion 3 est en panne pendant 5 jours", "jour": 4})
        assert r.status_code == 200, r.text
        corps = r.json()
        assert corps["source"] == "regles" and "1 perturbation" in corps["resume"]
        assert corps["evenements"][0] == {"type": "panne", "jour": 4, "duree_jours": 5,
                                          "camions_ids": ["benne_tasseuse-03"]}
        assert corps["actions"]["incidents"][0]["truck_id"] == "CAM-03"


# ---------------------------------------------------------------------------------------------- import

class FauxIngesteur:
    def __init__(self):
        self.recus = []

    def recevoir(self, feature, canal, source, index):
        from app.ingest.schema import SignalementFeature

        SignalementFeature.model_validate(feature)  # le contrat de la PWA est respecté
        self.recus.append(feature)

        class R:
            statut = "a_verifier"
        return 201, R()


def lancer(octets, nom, tmp_path, **kw):
    from app import db

    cx = db.connecter(tmp_path / "i.sqlite")
    ing = FauxIngesteur()
    return importer(octets, nom, charger(), cx, ing, None, None, **kw), ing, cx


def test_csv_point_virgule_decimales_francaises_et_colonnes_inversees(tmp_path):
    csv = ("Identifiant;Latitude;Longitude;Nature des déchets;Poids (kg);Date signalement\n"
           "A1;12,3714;-1,5197;ordures ménagères;1200;18/11/2026\n"
           "A2;-1,5301;12,3655;plastiques;300;2026-11-17\n"  # latitude et longitude inversées
           "A3;;;gravats;50;hier\n")  # sans position ni lieu : écartée
    r, ing, _ = lancer(csv.encode("cp1252"), "jury.csv", tmp_path)
    assert r["entite"] == "signalements" and r["comptes"]["signalements"] == 2
    assert r["anomalies_par_type"].get("coordonnées inversées") == 1
    assert r["anomalies_par_type"].get("position absente") == 1
    lon, lat = ing.recus[1]["geometry"]["coordinates"]
    assert (round(lon, 4), round(lat, 4)) == (-1.5301, 12.3655)
    assert ing.recus[0]["properties"]["type_depot"] == "menager"
    assert ing.recus[0]["properties"]["volume"] == "camion"  # 1,2 t → 3 m³ : classe la plus proche (6 m³) en échelle log
    assert "Données ingérées avec succès : 2 signalements de dépotoirs" in r["resume"]


def test_excel_points_de_regroupement(tmp_path):
    import pandas as pd

    tampon = io.BytesIO()
    pd.DataFrame({"Nom du site": ["PR Tampouy", "PR Cissin", "PR fantôme"], "lat": [12.40, 12.33, 48.85],
                  "long": [-1.55, -1.54, 2.35], "Capacité (m3)": [30, 45, 30]}).to_excel(tampon, index=False)
    r, _, cx = lancer(tampon.getvalue(), "points_regroupement.xlsx", tmp_path)
    assert r["entite"] == "points_regroupement" and r["comptes"]["points_regroupement"] == 2
    assert r["anomalies_par_type"].get("hors Ouagadougou") == 1
    assert cx.execute("SELECT COUNT(*) FROM imports_points").fetchone()[0] == 2
    assert "2 points de regroupement" in r["resume"]


def test_geojson_zones_polygones(tmp_path):
    carre = [[[-1.53, 12.36], [-1.52, 12.36], [-1.52, 12.37], [-1.53, 12.37], [-1.53, 12.36]]]
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": carre},
         "properties": {"nom_zone": f"Zone {i}", "habitants": 12000 + i}} for i in range(3)]}
    r, _, cx = lancer(json.dumps(fc).encode(), "zones_collecte.geojson", tmp_path)
    assert r["entite"] == "zones" and r["comptes"]["zones"] == 3
    assert cx.execute("SELECT population FROM imports_zones ORDER BY nom").fetchone()[0] == 12000


def test_json_imbrique_gps_texte_et_geocodage_par_nom(tmp_path):
    donnees = {"source": "jury", "data": [
        {"id": 1, "GPS": "12.3714, -1.5197", "volume_m3": 4},
        {"id": 2, "position": {"texte": "x"}, "quartier": "Tampouy", "volume_m3": 2},
        {"id": 3, "GPS": "POINT(-1.50 12.38)", "volume_m3": 1}]}
    r, ing, _ = lancer(json.dumps(donnees).encode(), "export.json", tmp_path)
    assert r["comptes"]["signalements"] == 3
    assert r["geocodes"] == 1
    geocode = next(f for f in ing.recus if "géocodé" in f["properties"]["commentaire"])
    assert geocode["properties"]["precision_m"] >= 100  # position approximative : passera « à vérifier »


def test_shapefile_zip_en_utm(tmp_path):
    import geopandas as gpd
    from shapely.geometry import Point

    gdf = gpd.GeoDataFrame({"NOM": ["Bac 1", "Bac 2"], "CAPACITE": [20, 25]},
                           geometry=[Point(653000, 1368000), Point(655000, 1370000)], crs=32630)
    dossier = tmp_path / "shp"
    dossier.mkdir()
    gdf.to_file(dossier / "bacs.shp")
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for f in dossier.iterdir():
            z.write(f, f.name)
    r, _, cx = lancer(tampon.getvalue(), "bacs_collecte.zip", tmp_path)
    assert r["comptes"]["points_regroupement"] == 2, r
    lon, lat = cx.execute("SELECT lon, lat FROM imports_points ORDER BY nom").fetchone()
    assert -1.7 < lon < -1.3 and 12.2 < lat < 12.5
    assert any("reprojetées" in a for a in r["avertissements"])


@pytest.mark.parametrize("octets,nom", [(b"", "vide.csv"), (b"{pas du json", "casse.geojson"),
                                        (b"PK\x03\x04garbage", "piege.zip"), (b"\x00\x01\x02", "binaire.xlsx")])
def test_fichiers_casses_ne_plantent_jamais(tmp_path, octets, nom):
    r, ing, _ = lancer(octets, nom, tmp_path)
    assert r["lisible"] is False and "illisible" in r["resume"].lower() or r["comptes"] == {
        "signalements": 0, "points_regroupement": 0, "zones": 0}
    assert ing.recus == []


def test_apercu_sans_integration(tmp_path):
    r, ing, cx = lancer(b"lat,lon,volume\n12.37,-1.52,3\n", "a.csv", tmp_path, appliquer=False)
    assert r["comptes"]["signalements"] == 1 and not r["applique"] and ing.recus == []
    assert "aperçu" in r["resume"]


def test_coordonnees_texte():
    assert _coordonnees_texte("12.3714, -1.5197") == (-1.5197, 12.3714)
    assert _coordonnees_texte("-1.5197;12.3714") == (-1.5197, 12.3714)
    assert _coordonnees_texte("POINT (-1.52 12.37)") == (-1.52, 12.37)
    lon, lat = _coordonnees_texte("12°22'17\"N 1°31'11\"W")
    assert round(lat, 2) == 12.37 and round(lon, 2) == -1.52


def test_api_import_intelligent_meme_circuit(tmp_path):
    app = create_app(chemin_db=tmp_path / "a.sqlite", auth=False)
    with TestClient(app) as c:
        csv = "lat,lon,type,volume\n12.3714,-1.5197,menager,2\n48.85,2.35,plastiques,1\n"
        r = c.post("/api/import/intelligent?nom=jury.csv", content=csv.encode())
        assert r.status_code == 200, r.text
        corps = r.json()
        # Le signalement hors de la commune est rejeté par le circuit commun, avec son motif.
        assert corps["comptes"]["signalements"] == 2
        assert sum(corps["bilan_signalements"].values()) == 2 and len(corps["bilan_signalements"]) == 2
        assert c.get("/api/import/intelligent/donnees").json()["features"] == []
        assert c.post("/api/import/intelligent?nom=x.geojson", content=b"{").json()["lisible"] is False


def test_lire_excel_plusieurs_feuilles():
    import pandas as pd

    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon) as w:
        pd.DataFrame({"a": [1]}).to_excel(w, sheet_name="notes", index=False)
        pd.DataFrame({"lat": [12.3, 12.4], "lon": [-1.5, -1.6]}).to_excel(w, sheet_name="donnees", index=False)
    t = lire(tampon.getvalue(), "x.xlsx")
    assert len(t.lignes) == 2 and "donnees" in t.format


# ---------------------------------------------------------------------------------------------- chemin Claude (simulé)

class _Bloc:
    def __init__(self, texte):
        self.type, self.text = "text", texte


class _Reponse:
    def __init__(self, texte, stop="end_turn"):
        self.content, self.stop_reason = [_Bloc(texte)], stop


def _faux_client(reponse, appels):
    class Client:
        def __init__(self, **kw):
            class Messages:
                def create(self, **params):
                    appels.append(params)
                    return reponse

            self.beta = type("Beta", (), {"messages": Messages()})()

    return Client


@pytest.mark.parametrize("reponse,source", [
    (_Reponse(json.dumps({"weather_impact": None, "incidents": [{"type": "truck_failure", "truck_id": "CAM-07",
                                                                 "count": None, "status": "out_of_service",
                                                                 "duration_days": 2, "name": None, "population": None,
                                                                 "factor": None, "start_day": None}],
                          "waste_signals": [], "unrecognized": []})), "claude"),
    (_Reponse("", stop="refusal"), "regles"),
    (_Reponse("{pas du json"), "regles"),
])
def test_console_par_claude_et_replis(monkeypatch, reponse, source):
    import anthropic

    from app.ai.console import interpreter

    appels = []
    monkeypatch.setenv("OUAGA_IA_LLM", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-de-test")
    monkeypatch.setattr(anthropic, "Anthropic", _faux_client(reponse, appels))
    actions, src, remarque = interpreter("le camion 7 est en panne pendant 2 jours")
    assert src == source
    assert appels and appels[0]["model"] == "claude-opus-5-5"
    assert appels[0]["output_config"]["format"]["type"] == "json_schema"
    assert appels[0]["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert actions.incidents[0].type == "truck_failure"  # Claude, ou les règles locales en repli
    if source == "regles":
        assert "règles locales" in remarque

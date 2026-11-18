"""Jeu de données GeoJSON ouvert complet : signalements, plan de gestion, demande, zones.

Tout est construit à partir d'une liste FERMÉE de champs (rien d'autre ne sort) puis validé
(`valider`) avant d'être écrit. Les produits du plan sont des ESTIMATIONS : ils portent
`origine = "estimee"` et un avertissement dans leurs métadonnées.
"""

from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from app.export.ouvert import LICENCE, collection, document_osm

PROJET = "Projet Assainissement de Ouaga"
ATTRIBUTION = ("© contributeurs OpenStreetMap (ODbL) ; bâtiments Google Open Buildings v3 (CC BY 4.0 / ODbL) ; "
               + PROJET)
AVERT_PLAN = ("Plan calculé par le planificateur à partir d'une demande ESTIMÉE (bâti Open Buildings calé sur une "
              "population provisoire) et de paramètres à confirmer avec la mairie. Ce n'est pas un plan officiel.")
AVERT_ZONES = ("Limites d'arrondissements : grille SYNTHÉTIQUE tant que des limites vérifiées ne sont pas fournies "
               "(aucune limite ouverte n'existe, OSM ne les contient pas).")
# Champs qui ne doivent JAMAIS apparaître dans un fichier public (identité, traçage, contenus libres).
CHAMPS_INTERDITS = {"appareil", "device_id", "equipe", "team", "agent", "agent_id", "photo", "photo_sha256",
                    "empreinte", "chemin", "commentaire", "note", "motif", "feature_json"}
BBOX_TOLERANCE = 0.05  # degrés : un quartier ajouté peut déborder un peu de la bbox de la commune


def _fc(titre: str, origine: str, features: list[dict], licence: str, avertissement: str, **meta) -> dict:
    return {"type": "FeatureCollection", "metadata": {
        "titre": titre, "licence": licence, "licence_statut": "à confirmer", "attribution": ATTRIBUTION,
        "genere_le": datetime.now(UTC).isoformat(), "nombre": len(features), "origine": origine,
        "avertissement": avertissement, **meta}, "features": features}


def _pt(lon: float, lat: float) -> dict:
    return {"type": "Point", "coordinates": [round(float(lon), 6), round(float(lat), 6)]}


# ------------------------------------------------------------------ plan de gestion

def points_regroupement(plan: dict, licence: str, frequence_jours: float, capacite_m3: float) -> dict:
    feats = [{"type": "Feature", "geometry": _pt(p["lon"], p["lat"]), "properties": {
        "id": p["id"], "zone": p["zone"], "population_desservie": p["population"],
        "volume_m3_j": p["volume_m3_j"], "capacite_m3": capacite_m3, "remplissage": p["remplissage"],
        "frequence_vidage_jours": frequence_jours, "jour_vidage": p["jour"] + 1,
        "distance_moyenne_m": p["distance_moy_m"], "charge_t": p["charge_t"],
        "statut": "existant" if p.get("existant") else ("nouveau" if p.get("nouveau") else "propose"),
        "origine": "estimee"}} for p in plan["points"]]
    return _fc("Points de regroupement proposés", "estimee", feats, licence, AVERT_PLAN,
               plan_id=plan.get("id"), scenario=plan.get("scenario"))


def tournees(plan: dict, licence: str) -> dict:
    feats = []
    for j in plan["jours"]:
        for t in j["tournees"]:
            geo = t.get("geometrie") or []
            if len(geo) < 2:
                continue
            arrets = [a for a in t["arrets"] if a.get("type") in ("point", "depotoir")]
            feats.append({"type": "Feature", "geometry": {
                "type": "LineString", "coordinates": [[round(x, 6), round(y, 6)] for x, y in geo]},
                "properties": {"jour": j["jour"] + 1, "camion": t["camion"], "type_camion": t["type"],
                               "capacite_t": t["capacite_t"], "arrets": len(arrets),
                               "points_visites": [a.get("nom") for a in arrets],
                               "voyages_decharge": t["voyages"], "km": t["km"], "duree_h": t["duree_h"],
                               "charge_t": t["charge_t"], "cout_fcfa": t["cout_fcfa"], "origine": "estimee"}})
    return _fc("Tournées de collecte (par camion et par jour)", "estimee", feats, licence, AVERT_PLAN,
               plan_id=plan.get("id"), scenario=plan.get("scenario"),
               note_geometrie="Tracés sur le réseau routier OSM ; heures de service à partir de 6 h.")


def besoins_non_servis(plan: dict, licence: str) -> dict:
    feats = []
    for b in plan.get("non_servis", []):
        if b.get("lon") is None or b.get("lat") is None:
            continue
        feats.append({"type": "Feature", "geometry": _pt(b["lon"], b["lat"]), "properties": {
            "type": b.get("type"), "zone": b.get("zone"), "raison": b.get("raison"),
            "population": b.get("population"), "volume_m3_j": b.get("volume_m3_j"),
            "charge_t": b.get("charge_t"), "jour": (b["jour"] + 1) if isinstance(b.get("jour"), int) else None,
            "origine": "estimee"}})
    return _fc("Besoins non servis et leur raison", "estimee", feats, licence, AVERT_PLAN,
               plan_id=plan.get("id"), scenario=plan.get("scenario"))


# ------------------------------------------------------------------ demande et zones

def demande_mailles(dem, perimetre, taille_m: float, licence: str) -> dict:
    """Mailles carrées de la demande (mêmes mailles que le planificateur)."""
    from app.geo.util import ProjectionLocale

    c = perimetre.centroid
    proj = ProjectionLocale(c.x, c.y)
    x, y = proj.xy(dem.lon, dem.lat)
    h = taille_m / 2
    feats = []
    nb = dem.nb_batiments if len(dem.nb_batiments) == dem.n else np.zeros(dem.n)
    surf = dem.surface_batie_m2 if len(dem.surface_batie_m2) == dem.n else np.zeros(dem.n)
    for i in range(dem.n):
        xs = np.array([x[i] - h, x[i] + h, x[i] + h, x[i] - h, x[i] - h])
        ys = np.array([y[i] - h, y[i] - h, y[i] + h, y[i] + h, y[i] - h])
        lo, la = proj.lonlat(xs, ys)
        feats.append({"type": "Feature", "geometry": {
            "type": "Polygon", "coordinates": [[[round(float(a), 6), round(float(b), 6)] for a, b in zip(lo, la)]]},
            "properties": {"id": f"M{i:05d}", "zone": str(dem.zone[i]), "population": round(float(dem.population[i]), 1),
                           "volume_m3_j": round(float(dem.volume_m3_j[i]), 3),
                           "batiments": int(nb[i]), "surface_batie_m2": round(float(surf[i])),
                           "methode": dem.methode, "origine": "estimee"}})
    return _fc(f"Demande estimée par maille de {taille_m:g} m", "estimee", feats, licence,
               "Population provisoire répartie selon le bâti (Open Buildings) ou, à défaut, la voirie : estimation, "
               "pas un recensement.", methode=dem.methode, source_bati=dem.source_bati, taille_maille_m=taille_m)


def arrondissements(zones: dict, dem, plan: dict, licence: str) -> dict:
    pop, vol, nbat = defaultdict(float), defaultdict(float), defaultdict(int)
    nb = dem.nb_batiments if len(dem.nb_batiments) == dem.n else np.zeros(dem.n, dtype=int)
    for z, p, v, b in zip(dem.zone, dem.population, dem.volume_m3_j, nb):
        pop[str(z)] += float(p)
        vol[str(z)] += float(v)
        nbat[str(z)] += int(b)
    pts, coll = defaultdict(int), defaultdict(float)
    for p in plan["points"]:
        pts[p["zone"]] += 1
        coll[p["zone"]] += p["charge_t"]
    n_jours = max(1, len(plan["jours"]))
    ns = defaultdict(int)
    for b in plan.get("non_servis", []):
        ns[str(b.get("zone"))] += int(b.get("population") or 0)
    feats = []
    for f in zones["features"]:
        nom = f["properties"].get("nom")
        feats.append({"type": "Feature", "geometry": f["geometry"], "properties": {
            "id": f["properties"].get("id"), "nom": nom, "origine_limites": f["properties"].get("origine", "terrain"),
            "population_estimee": round(pop[nom]), "batiments": nbat[nom],
            "production_m3_j": round(vol[nom], 1), "points_regroupement": pts[nom],
            "collecte_planifiee_t_j": round(coll[nom] / n_jours, 1),
            "population_non_servie": ns[nom], "origine": "estimee"}})
    synthetique = any(f["properties"]["origine_limites"] == "synthetique" for f in feats)
    return _fc("Arrondissements et indicateurs du plan", "estimee", feats, licence,
               AVERT_PLAN + (" " + AVERT_ZONES if synthetique else ""), plan_id=plan.get("id"))


# ------------------------------------------------------------------ assemblage, schéma, validation

FICHIERS: dict[str, dict[str, Any]] = {
    "signalements_verifies.geojson": {"geom": {"Point"}, "titre": "Signalements de terrain confirmés par Laabal",
                                      "requis": ["id", "date", "statut", "origine"]},
    "signalements_synthetiques.geojson": {"geom": {"Point"}, "titre": "Signalements fictifs de démonstration",
                                          "requis": ["id", "statut", "origine"]},
    "points_regroupement.geojson": {"geom": {"Point"}, "titre": "Points de regroupement proposés",
                                    "requis": ["id", "zone", "volume_m3_j", "capacite_m3", "statut"]},
    "tournees.geojson": {"geom": {"LineString"}, "titre": "Tournées de collecte",
                         "requis": ["jour", "camion", "km", "charge_t"]},
    "besoins_non_servis.geojson": {"geom": {"Point"}, "titre": "Besoins non servis", "requis": ["raison"]},
    "demande_mailles.geojson": {"geom": {"Polygon"}, "titre": "Demande estimée par maille",
                                "requis": ["id", "population", "volume_m3_j", "methode"]},
    "arrondissements.geojson": {"geom": {"Polygon", "MultiPolygon"}, "titre": "Arrondissements et indicateurs",
                                "requis": ["nom", "origine_limites", "population_estimee"]},
}

UNITES = {"volume_m3": "m³", "volume_m3_j": "m³/jour", "capacite_m3": "m³", "population": "habitants",
          "population_desservie": "habitants", "population_estimee": "habitants", "population_non_servie": "habitants",
          "km": "km", "duree_h": "heures", "charge_t": "tonnes", "capacite_t": "tonnes", "cout_fcfa": "FCFA",
          "surface_batie_m2": "m²", "distance_moyenne_m": "m", "production_m3_j": "m³/jour",
          "collecte_planifiee_t_j": "tonnes/jour", "frequence_vidage_jours": "jours", "remplissage": "part (0–1)"}


def _type_champ(v: Any) -> str:
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    if isinstance(v, list):
        return "array"
    return "string"


def _schema(fc: dict) -> dict:
    champs: dict[str, str] = {}
    for f in fc["features"]:
        for k, v in f["properties"].items():
            if v is not None:
                champs.setdefault(k, _type_champ(v))
    return {"fields": [{"name": k, "type": t, **({"unit": UNITES[k]} if k in UNITES else {})}
                       for k, t in champs.items()]}


def datapackage(jeux: dict[str, dict]) -> dict:
    return {
        "profile": "data-package", "name": "assainissement-ouagadougou",
        "title": "Assainissement de Ouagadougou — signalements, plan de collecte et demande estimée",
        "description": "Jeu ouvert produit par l'outil d'aide à la décision : signalements vérifiés, points de "
                       "regroupement, tournées, besoins non servis, demande par maille et indicateurs par zone.",
        "created": datetime.now(UTC).isoformat(), "version": "1.0.0",
        "licenses": [{"name": "ODbL-1.0", "title": "Open Database License 1.0",
                      "path": "https://opendatacommons.org/licenses/odbl/1-0/"}],
        "sources": [
            {"title": "OpenStreetMap (réseau routier, lieux, limites)", "path": "https://www.openstreetmap.org/copyright"},
            {"title": "Google Open Buildings v3 (bâtiments, CC BY 4.0 / ODbL)",
             "path": "https://sites.research.google/open-buildings/"},
            {"title": PROJET + " (signalements, paramètres, plan)"},
        ],
        "resources": [{
            "name": nom.removesuffix(".geojson"), "path": nom, "format": "geojson",
            "mediatype": "application/geo+json", "encoding": "utf-8", "title": FICHIERS[nom]["titre"],
            "description": fc["metadata"].get("avertissement", ""), "count": len(fc["features"]),
            "origine": fc["metadata"].get("origine"), "schema": _schema(fc),
        } for nom, fc in jeux.items()],
    }


def _coords(g: dict):
    t, c = g["type"], g["coordinates"]
    if t == "Point":
        yield c
    elif t == "LineString":
        yield from c
    elif t == "Polygon":
        for anneau in c:
            yield from anneau
    elif t == "MultiPolygon":
        for poly in c:
            for anneau in poly:
                yield from anneau


def valider(jeux: dict[str, dict], bbox: tuple[float, float, float, float], paquet: dict | None = None) -> list[str]:
    """Liste des erreurs (vide = jeu publiable)."""
    erreurs: list[str] = []
    o, s, e, n = bbox
    tol = BBOX_TOLERANCE
    for nom, fc in jeux.items():
        regle = FICHIERS.get(nom)
        if regle is None:
            erreurs.append(f"{nom} : fichier inconnu")
            continue
        if fc.get("type") != "FeatureCollection" or not isinstance(fc.get("features"), list):
            erreurs.append(f"{nom} : pas une FeatureCollection")
            continue
        meta = fc.get("metadata", {})
        for cle in ("licence", "attribution", "origine", "avertissement"):
            if not meta.get(cle):
                erreurs.append(f"{nom} : métadonnée « {cle} » manquante")
        for i, f in enumerate(fc["features"]):
            g = f.get("geometry") or {}
            if g.get("type") not in regle["geom"]:
                erreurs.append(f"{nom}[{i}] : géométrie {g.get('type')} inattendue")
                continue
            for x, y in _coords(g):
                if not (o - tol <= x <= e + tol and s - tol <= y <= n + tol):
                    erreurs.append(f"{nom}[{i}] : coordonnée hors de la commune ({x}, {y})")
                    break
            props = f.get("properties") or {}
            interdits = CHAMPS_INTERDITS & set(props)
            if interdits:
                erreurs.append(f"{nom}[{i}] : champ(s) interdit(s) {sorted(interdits)}")
            manquants = [k for k in regle["requis"] if k not in props]
            if manquants:
                erreurs.append(f"{nom}[{i}] : champ(s) requis manquant(s) {manquants}")
            if "origine" in props and props["origine"] not in ("terrain", "synthetique", "estimee"):
                erreurs.append(f"{nom}[{i}] : origine « {props['origine']} » inconnue")
            if len(erreurs) > 50:
                return erreurs
    if paquet is not None:
        declares = {r["path"]: r["count"] for r in paquet["resources"]}
        for nom, fc in jeux.items():
            if declares.get(nom) != len(fc["features"]):
                erreurs.append(f"datapackage.json : {nom} déclaré {declares.get(nom)} éléments, {len(fc['features'])} présents")
        for chemin in set(declares) - set(jeux):
            erreurs.append(f"datapackage.json : {chemin} déclaré mais absent")
    return erreurs


def construire(cx: sqlite3.Connection, plan: dict, params, dem, perimetre, zones,
               licence: str = LICENCE) -> dict[str, dict]:
    f = params.frequences.vidage_points_jours
    synthetiques = collection(cx, synthetique=True, licence=licence)
    # Les pièges rejetés pour position hors commune (coordonnées inversées, autre ville…) n'ont pas leur place
    # dans un jeu géographique public : on les écarte en le disant.
    o, s, e, n = params.zone.bbox
    gardes = [ft for ft in synthetiques["features"]
              if o <= ft["geometry"]["coordinates"][0] <= e and s <= ft["geometry"]["coordinates"][1] <= n]
    ecartes = len(synthetiques["features"]) - len(gardes)
    synthetiques["features"] = gardes
    synthetiques["metadata"].update(nombre=len(gardes), ecartes_hors_commune=ecartes)
    if ecartes:
        synthetiques["metadata"]["avertissement"] += (f" {ecartes} signalement(s) piégé(s) situé(s) hors de la commune "
                                                      "(rejetés par le contrôle de périmètre) ne sont pas publiés.")
    jeux = {
        "signalements_verifies.geojson": collection(cx, licence=licence),
        "signalements_synthetiques.geojson": synthetiques,
        "points_regroupement.geojson": points_regroupement(plan, licence, f, params.points_regroupement.capacite_m3),
        "tournees.geojson": tournees(plan, licence),
        "besoins_non_servis.geojson": besoins_non_servis(plan, licence),
        "demande_mailles.geojson": demande_mailles(dem, perimetre, params.optimisation.taille_maille_m, licence),
        "arrondissements.geojson": arrondissements(zones, dem, plan, licence),
    }
    return jeux


def lisezmoi(jeux: dict[str, dict], plan: dict, dem) -> str:
    lignes = [
        "# Jeu de données ouvert — Assainissement de Ouagadougou", "",
        f"Généré le {datetime.now(UTC):%Y-%m-%d %H:%M} UTC à partir du plan n°{plan.get('id', '—')} "
        f"(scénario « {plan.get('scenario')} »). Régénération : `cd backend; .venv\\Scripts\\python -m app.export`.", "",
        "| Fichier | Contenu | Éléments | Origine |", "|---|---|---:|---|",
    ]
    for nom, fc in jeux.items():
        lignes.append(f"| `{nom}` | {FICHIERS[nom]['titre']} | {len(fc['features'])} | {fc['metadata']['origine']} |")
    lignes += ["| `export_osm_a_examiner.osm` | Brouillon JOSM des signalements confirmés (jamais téléversé) | — | terrain |",
               "| `datapackage.json` | Description Frictionless : schémas des champs, unités, licences, sources | — | — |", ""]
    resume = dem.resume()
    lignes += [
        "## Provenance", "",
        "- **Réseau routier, lieux, contour de la commune** : OpenStreetMap, © contributeurs OpenStreetMap, ODbL.",
        f"- **Bâti** : Google Open Buildings v3 (CC BY 4.0 ou ODbL au choix), "
        + (f"{resume.get('batiments', 0):,} bâtiments retenus (confiance ≥ {dem.source_bati.get('confiance_min')})."
           .replace(",", " ") if dem.methode == "open_buildings" else "non utilisé pour ce plan (repli : voirie OSM)."),
        "- **Signalements** : application terrain et imports, vérifiés par la brigade Laabal ; "
        "les signalements fictifs sont dans un fichier séparé.",
        "- **Plan** (points, tournées, non-servis) : calculé par le planificateur (OR-Tools) — `origine = estimee`.", "",
        "## Ce que ces données ne sont pas", "",
        "- La population par maille est une **estimation** (population provisoire répartie selon le bâti), pas un recensement.",
        "- Les paramètres (flotte, budget, production par habitant…) sont **provisoires**, à confirmer avec la mairie.",
        "- " + AVERT_ZONES,
        "- Les signalements vérifiés sont arrondis à 5 décimales ; identifiants d'appareils, équipes, commentaires, "
        "photos et empreintes sont exclus.", "",
        "## Licence", "",
        "Base de données proposée sous **ODbL 1.0** (obligatoire pour les dérivés d'OpenStreetMap), à confirmer avec les "
        "détenteurs des droits avant diffusion. Attribution : " + ATTRIBUTION + ".", "",
    ]
    return "\n".join(lignes)


def zip_jeu(jeux: dict[str, dict], paquet: dict, texte: str, osm: bytes) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, fc in jeux.items():
            z.writestr(nom, json.dumps(fc, ensure_ascii=False))
        z.writestr("datapackage.json", json.dumps(paquet, ensure_ascii=False, indent=2))
        z.writestr("LISEZMOI.md", texte)
        z.writestr("export_osm_a_examiner.osm", osm)
    return tampon.getvalue()


def plan_de_reference(cx: sqlite3.Connection, plan_id: int | None = None) -> dict | None:
    if plan_id is not None:
        r = cx.execute("SELECT id, plan_json FROM plans WHERE id = ?", (plan_id,)).fetchone()
    else:
        r = (cx.execute("SELECT id, plan_json FROM plans WHERE scenario = 'reference' ORDER BY id DESC LIMIT 1")
             .fetchone() or cx.execute("SELECT id, plan_json FROM plans ORDER BY id DESC LIMIT 1").fetchone())
    return {"id": r["id"], **json.loads(r["plan_json"])} if r else None


def produire(cx: sqlite3.Connection, plan: dict, reseau, licence: str = LICENCE):
    """Paramètres du plan → demande recalculée (mêmes mailles) → jeux + datapackage + LISEZMOI + OSM."""
    from app.geo.zone import arrondissements as zones_de, perimetre as perimetre_de
    from app.params.loader import charger, lister_scenarios
    from app.plan import demande as dm

    scen = plan.get("scenario") if plan.get("scenario") in lister_scenarios() else None
    params = charger(scen, plan.get("surcharges"))
    per, _ = perimetre_de(params)
    zones = zones_de(params)
    dem = dm.estimer(params, reseau, per, zones)
    jeux = construire(cx, plan, params, dem, per, zones, licence)
    paquet = datapackage(jeux)
    erreurs = valider(jeux, params.zone.bbox, paquet)
    return jeux, paquet, lisezmoi(jeux, plan, dem), document_osm(jeux["signalements_verifies.geojson"]), erreurs


def ecrire_dossier(dossier: Path, jeux, paquet, texte: str, osm: bytes, ecrire) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, fc in jeux.items():
        ecrire(dossier / nom, json.dumps(fc, ensure_ascii=False, indent=1).encode("utf-8"))
    ecrire(dossier / "datapackage.json", json.dumps(paquet, ensure_ascii=False, indent=2).encode("utf-8"))
    ecrire(dossier / "LISEZMOI.md", texte.encode("utf-8"))
    ecrire(dossier / "export_osm_a_examiner.osm", osm)

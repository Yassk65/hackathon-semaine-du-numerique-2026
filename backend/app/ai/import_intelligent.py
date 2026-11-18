"""Import intelligent d'un jeu de données inconnu (CSV, Excel, GeoJSON/JSON, Shapefile) → données du simulateur.

1. LIRE le fichier, quel que soit son format, sans jamais planter (un fichier illisible donne un rapport).
2. PROFILER les colonnes : type, exemples, plages de valeurs.
3. ASSOCIER les colonnes au schéma canonique : règles (synonymes + contrôle des valeurs : une latitude de
   Ouagadougou est vers 12,4, une longitude vers −1,5) ; Claude affine si disponible. Chaque association
   est montrée avec sa méthode et sa confiance.
4. RECONNAÎTRE les entités : signalements de dépotoirs, points de regroupement, zones de collecte.
5. NORMALISER : coordonnées (colonnes séparées, « lat, lon », WKT, UTM 30N, inversées), unités (t → m³,
   kg → t), dates ; GÉOCODER de façon approximative les lignes sans coordonnées (quartier, marché…).
6. INTÉGRER : les signalements passent par le MÊME circuit que la PWA (contrôles, pièges, file Laabal) ;
   points et zones sont enregistrés et servent au prochain calcul du plan. Les anomalies sont listées, ligne
   par ligne, sans interrompre le simulateur ni la carte.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import sqlite3
import tempfile
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.ai import llm
from app.ai.geocodage import Gazetier, normaliser
from app.params.models import Parametres

ESPACE_NOMS = uuid.UUID("6f1c3c8e-5d0b-4f0f-9a43-0b7b5a1e2c11")  # ids stables : un ré-import ne duplique rien
MAX_ANOMALIES = 80
MAX_LIGNES = 20_000
ENTITES = ("signalements", "points_regroupement", "zones")
LIBELLES = {"signalements": "signalements de dépotoirs", "points_regroupement": "points de regroupement",
            "zones": "zones de collecte"}

SCHEMA_IMPORTS = """
CREATE TABLE IF NOT EXISTS imports_points (
  id TEXT PRIMARY KEY, nom TEXT NOT NULL, lon REAL NOT NULL, lat REAL NOT NULL, capacite_m3 REAL, zone TEXT,
  source TEXT NOT NULL, importe_le TEXT NOT NULL, precision_m REAL, geocode INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS imports_zones (
  id TEXT PRIMARY KEY, nom TEXT NOT NULL, population REAL, menages REAL, geometrie TEXT NOT NULL,
  lon REAL NOT NULL, lat REAL NOT NULL, source TEXT NOT NULL, importe_le TEXT NOT NULL
);
"""

# ---------------------------------------------------------------------------------------------- schéma canonique

CHAMPS: dict[str, list[str]] = {
    "id": ["id", "identifiant", "uuid", "code", "ref", "reference", "numero", "num", "fid", "objectid", "gid"],
    "lat": ["lat", "latitude", "y", "lat_dd", "coord_y", "gps_lat", "latitud", "northing"],
    "lon": ["lon", "lng", "long", "longitude", "x", "lon_dd", "coord_x", "gps_lon", "gps_long", "easting"],
    "coordonnees": ["gps", "coordonnees", "coordonnee", "coords", "coord", "position", "geolocalisation", "localisation_gps",
                    "point", "geometry", "geometrie", "wkt", "location", "latlon", "lat_lon"],
    "nom": ["nom", "name", "libelle", "designation", "intitule", "site", "nom_site", "titre", "label", "nom_point"],
    "lieu": ["lieu", "adresse", "address", "localisation", "localite", "emplacement", "repere", "endroit", "place",
             "situation"],
    "quartier": ["quartier", "secteur", "zone", "arrondissement", "nom_quartier", "district", "commune", "village",
                 "nom_zone", "neighbourhood", "suburb"],
    "type": ["type", "type_depot", "categorie", "nature", "type_dechet", "type_dechets", "classe", "kind", "category",
             "dechet", "dechets", "entite", "objet"],
    "volume_m3": ["volume", "volume_m3", "vol_m3", "vol", "m3", "volume_estime", "quantite_m3", "volume_dechets"],
    "poids_t": ["poids", "poids_t", "poids_tonnes", "tonnage", "tonnes", "masse", "weight", "quantite_t", "poids_kg",
                "kg", "quantite"],
    "capacite_m3": ["capacite", "capacite_m3", "capacity", "volume_max", "taille_bac", "contenance", "nb_bacs"],
    "population": ["population", "pop", "habitants", "nb_habitants", "nombre_habitants", "residents", "inhabitants"],
    "menages": ["menages", "nb_menages", "households", "foyers", "concessions"],
    "date": ["date", "cree_le", "date_signalement", "horodatage", "timestamp", "datetime", "date_creation", "jour",
             "created_at", "date_obs", "observe_le"],
    "commentaire": ["commentaire", "description", "remarque", "observation", "note", "notes", "details", "comment"],
    "precision_m": ["precision", "precision_m", "accuracy", "accuracy_m", "erreur_gps", "hdop"],
}
DESCRIPTIONS = {
    "id": "identifiant de la ligne", "lat": "latitude (WGS84)", "lon": "longitude (WGS84)",
    "coordonnees": "coordonnées combinées (« 12.37, -1.52 », WKT…)", "nom": "nom du site",
    "lieu": "adresse ou repère en texte", "quartier": "quartier, secteur ou zone", "type": "type ou catégorie",
    "volume_m3": "volume (m³)", "poids_t": "poids (t ou kg)", "capacite_m3": "capacité (m³)", "population": "population",
    "menages": "nombre de ménages", "date": "date", "commentaire": "commentaire", "precision_m": "précision GPS (m)",
}
MOTS_ENTITES = {
    "points_regroupement": ["point de regroupement", "regroupement", "pr", "bac", "conteneur", "container", "benne",
                            "centre de transit", "site de collecte", "point de collecte", "depot autorise", "pre collecte"],
    "zones": ["zone", "zones", "secteur", "quartier", "arrondissement", "zone de collecte", "perimetre", "ilot"],
    "signalements": ["depotoir", "depot sauvage", "depots sauvages", "signalement", "decharge sauvage", "tas",
                     "ordures", "dechets sauvages", "incident", "alerte"],
}
TYPES_DEPOT = {"menager": ["menager", "menagers", "ordures", "om", "domestique"], "plastiques": ["plastique", "plastiques", "sachet"],
               "gravats": ["gravat", "gravats", "construction", "btp", "debris"],
               "vegetaux": ["vegetal", "vegetaux", "vert", "verts", "feuilles", "branches"],
               "mixte": ["mixte", "melange", "divers", "tout venant"]}


# ---------------------------------------------------------------------------------------------- lecture

@dataclass
class Table:
    format: str
    lignes: list[dict[str, Any]]
    geometries: list[dict | None]
    colonnes: list[str]
    avertissements: list[str] = field(default_factory=list)


class FichierIllisible(Exception):
    pass


def lire(octets: bytes, nom: str) -> Table:
    ext = Path(nom).suffix.lower()
    if not octets:
        raise FichierIllisible("Fichier vide")
    if ext in (".geojson", ".json") or (not ext and octets.lstrip()[:1] in (b"{", b"[")):
        return _lire_json(octets)
    if ext in (".xlsx", ".xlsm", ".xls"):
        return _lire_excel(octets)
    if ext in (".zip", ".shp", ".gpkg", ".kml"):
        return _lire_geo(octets, nom)
    return _lire_csv(octets)


def _texte(octets: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return octets.decode(enc)
        except UnicodeDecodeError:
            continue
    raise FichierIllisible("Encodage non reconnu")


def _lire_csv(octets: bytes) -> Table:
    texte = _texte(octets)
    echantillon = texte[:20_000]
    try:
        dialecte = csv.Sniffer().sniff(echantillon, delimiters=",;\t|")
        sep = dialecte.delimiter
    except csv.Error:
        sep = ";" if echantillon.count(";") > echantillon.count(",") else ","
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=sep)
    lignes = [dict(r) for _, r in zip(range(MAX_LIGNES), lecteur, strict=False)]
    if not lecteur.fieldnames:
        raise FichierIllisible("Aucune colonne trouvée")
    colonnes = [c for c in lecteur.fieldnames if c is not None]
    for r in lignes:
        r.pop(None, None)
    return Table(f"CSV (séparateur « {sep} »)", lignes, [None] * len(lignes), colonnes)


def _lire_excel(octets: bytes) -> Table:
    import pandas as pd

    try:
        feuilles = pd.read_excel(io.BytesIO(octets), sheet_name=None, dtype=object)
    except Exception as e:
        raise FichierIllisible(f"Classeur illisible : {e}") from e
    feuilles = {n: f.dropna(how="all").dropna(axis=1, how="all") for n, f in feuilles.items()}
    nom, df = max(feuilles.items(), key=lambda kv: len(kv[1]))
    av = [f"Classeur de {len(feuilles)} feuilles : « {nom} » lue (la plus grande)."] if len(feuilles) > 1 else []
    df = df.head(MAX_LIGNES)
    df.columns = [str(c) for c in df.columns]
    lignes = [{k: (None if _vide(v) else v) for k, v in r.items()} for r in df.to_dict("records")]
    return Table(f"Excel (feuille « {nom} »)", lignes, [None] * len(lignes), list(df.columns), av)


def _lire_json(octets: bytes) -> Table:
    try:
        brut = json.loads(_texte(octets))
    except json.JSONDecodeError as e:
        raise FichierIllisible(f"JSON illisible : {e}") from e
    if isinstance(brut, dict) and brut.get("type") == "FeatureCollection":
        feats = [f for f in brut.get("features") or [] if isinstance(f, dict)][:MAX_LIGNES]
        lignes = [dict(f.get("properties") or {}) for f in feats]
        geoms = [f.get("geometry") if isinstance(f.get("geometry"), dict) else None for f in feats]
        av = []
        crs = ((brut.get("crs") or {}).get("properties") or {}).get("name", "")
        if crs and "4326" not in crs and "CRS84" not in crs:
            geoms, av = _reprojeter(geoms, crs)
        return Table("GeoJSON", lignes, geoms, _colonnes(lignes), av)
    if isinstance(brut, dict) and brut.get("type") == "Feature":
        return Table("GeoJSON (une entité)", [dict(brut.get("properties") or {})], [brut.get("geometry")],
                     list((brut.get("properties") or {}).keys()))
    if isinstance(brut, dict):  # {"data": [...]} ou {"points": [...], ...} : la plus grande liste d'objets
        listes = [(k, v) for k, v in brut.items() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if not listes:
            raise FichierIllisible("JSON sans liste d'enregistrements")
        _, brut = max(listes, key=lambda kv: len(kv[1]))
    if not isinstance(brut, list):
        raise FichierIllisible("JSON : attendu une liste d'objets ou une FeatureCollection")
    lignes = [_aplatir(x) for x in brut[:MAX_LIGNES] if isinstance(x, dict)]
    geoms = [x.get("geometry") if isinstance(x.get("geometry"), dict) and "type" in x["geometry"] else None
             for x in brut[:MAX_LIGNES] if isinstance(x, dict)]
    return Table("JSON", lignes, geoms, _colonnes(lignes))


def _lire_geo(octets: bytes, nom: str) -> Table:
    import geopandas as gpd

    with tempfile.TemporaryDirectory() as dossier:
        racine = Path(dossier)
        cible = racine / Path(nom).name
        av: list[str] = []
        if Path(nom).suffix.lower() == ".zip":
            with zipfile.ZipFile(io.BytesIO(octets)) as z:
                for membre in z.namelist():  # extraction sûre : pas de chemin absolu ni de « .. »
                    p = Path(membre)
                    if p.is_absolute() or ".." in p.parts or membre.endswith("/"):
                        continue
                    (racine / p.name).write_bytes(z.read(membre))
            candidats = sorted(racine.glob("*.shp")) or sorted(racine.glob("*.gpkg")) or sorted(racine.glob("*.geojson"))
            if not candidats:
                raise FichierIllisible("Archive sans Shapefile (.shp), GeoPackage ou GeoJSON")
            cible = candidats[0]
        else:
            cible.write_bytes(octets)
            if cible.suffix.lower() == ".shp":
                av.append("Shapefile seul (sans .dbf ni .shx) : géométries lues, attributs absents. Déposez plutôt "
                          "une archive .zip contenant .shp, .shx, .dbf et .prj.")
        try:
            import os

            os.environ.setdefault("SHAPE_RESTORE_SHX", "YES")
            gdf = gpd.read_file(cible)
        except Exception as e:
            raise FichierIllisible(f"Fichier géographique illisible : {e}") from e
    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        av.append(f"Coordonnées reprojetées de {gdf.crs.to_string()} vers WGS84.")
        gdf = gdf.to_crs(4326)
    elif gdf.crs is None:
        av.append("Système de coordonnées absent (.prj manquant) : WGS84 supposé, vérifié ensuite sur les valeurs.")
    gdf = gdf.head(MAX_LIGNES)
    attributs = gdf.drop(columns="geometry")
    lignes = [{str(k): (None if _vide(v) else v) for k, v in r.items()} for r in attributs.to_dict("records")]
    geoms = [json.loads(json.dumps(g.__geo_interface__)) if g is not None and not g.is_empty else None
             for g in gdf.geometry]
    return Table("Shapefile" if cible.suffix.lower() == ".shp" else cible.suffix.lstrip(".").upper(), lignes, geoms,
                 [str(c) for c in attributs.columns], av)


def _reprojeter(geoms: list[dict | None], crs: str) -> tuple[list[dict | None], list[str]]:
    try:
        from pyproj import Transformer
        from shapely.geometry import mapping, shape
        from shapely.ops import transform

        t = Transformer.from_crs(crs, 4326, always_xy=True)
        return ([mapping(transform(t.transform, shape(g))) if g else None for g in geoms],
                [f"Coordonnées reprojetées de {crs} vers WGS84."])
    except Exception:  # noqa: BLE001
        return geoms, [f"Système {crs} non reconnu : coordonnées laissées telles quelles."]


def _aplatir(d: dict, prefixe: str = "") -> dict:
    out: dict[str, Any] = {}
    for k, v in d.items():
        cle = f"{prefixe}{k}"
        if isinstance(v, dict) and k != "geometry":
            out.update(_aplatir(v, cle + "_"))
        elif k != "geometry":
            out[cle] = v
    return out


def _colonnes(lignes: list[dict]) -> list[str]:
    vues: dict[str, None] = {}
    for r in lignes[:500]:
        vues.update(dict.fromkeys(map(str, r.keys())))
    return list(vues)


def _vide(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return isinstance(v, str) and v.strip().lower() in ("", "nan", "null", "none", "na", "n/a", "-", "?")


# ---------------------------------------------------------------------------------------------- profil et association

def _nombre(v: Any) -> float | None:
    if _vide(v):
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(float(v)) else None
    t = str(v).strip().replace(" ", "").replace(" ", "")
    t = re.sub(r"[^\d,.\-eE]", "", t)
    if t.count(",") == 1 and t.count(".") == 0:
        t = t.replace(",", ".")
    elif t.count(",") >= 1 and t.count(".") == 1:
        t = t.replace(",", "")
    try:
        x = float(t)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def profiler(table: Table) -> list[dict[str, Any]]:
    profils = []
    for c in table.colonnes:
        valeurs = [r.get(c) for r in table.lignes]
        pleines = [v for v in valeurs if not _vide(v)]
        nums = [x for x in (_nombre(v) for v in pleines) if x is not None]
        numerique = len(nums) >= max(1, 0.8 * len(pleines))
        exemples = list(dict.fromkeys(str(v)[:60] for v in pleines))[:5]
        profils.append({"colonne": c, "remplies": len(pleines), "vides": len(valeurs) - len(pleines),
                        "numerique": numerique, "min": min(nums) if numerique and nums else None,
                        "max": max(nums) if numerique and nums else None, "exemples": exemples})
    return profils


def _score_nom(colonne: str, synonymes: list[str]) -> float:
    n = normaliser(colonne).replace(" ", "_")
    mots = set(normaliser(colonne).split())
    meilleur = 0.0
    for s in synonymes:
        if n == s:
            return 1.0
        if s in mots or n.startswith(s + "_") or n.endswith("_" + s):
            meilleur = max(meilleur, 0.8)
        elif len(s) >= 4 and s in n:
            meilleur = max(meilleur, 0.6)
    return meilleur


def associer_regles(profils: list[dict], table: Table) -> dict[str, tuple[str, float]]:
    """Canonique → (colonne, confiance), par les noms puis vérifié/complété par les valeurs."""
    o, s_, e, n_ = BBOX_OUAGA
    choix: dict[str, tuple[str, float]] = {}
    pris: set[str] = set()
    candidats = []
    for p in profils:
        for champ, syn in CHAMPS.items():
            sc = _score_nom(p["colonne"], syn)
            if not sc:
                continue
            # Contrôle des valeurs : une latitude doit ressembler à une latitude de Ouagadougou, etc.
            if champ == "lat" and p["numerique"] and p["min"] is not None:
                sc += 0.3 if s_ - 1 <= p["min"] and p["max"] <= n_ + 1 else (-0.2 if p["max"] > 90 else 0)
            if champ == "lon" and p["numerique"] and p["min"] is not None:
                sc += 0.3 if o - 1 <= p["min"] and p["max"] <= e + 1 else (-0.2 if abs(p["max"]) > 180 else 0)
            if champ in ("volume_m3", "poids_t", "capacite_m3", "population", "menages", "precision_m") and not p["numerique"]:
                sc -= 0.3
            candidats.append((sc, champ, p["colonne"]))
    for sc, champ, col in sorted(candidats, reverse=True):
        if sc >= 0.5 and champ not in choix and col not in pris:
            choix[champ] = (col, round(min(sc, 1.0), 2))
            pris.add(col)
    # Valeurs seules : deux colonnes numériques qui tombent dans l'emprise de Ouagadougou sans nom explicite.
    if "lat" not in choix or "lon" not in choix:
        for p in profils:
            if p["colonne"] in pris or not p["numerique"] or p["min"] is None:
                continue
            if "lat" not in choix and s_ - 0.5 <= p["min"] and p["max"] <= n_ + 0.5:
                choix["lat"] = (p["colonne"], 0.6)
                pris.add(p["colonne"])
            elif "lon" not in choix and o - 0.5 <= p["min"] and p["max"] <= e + 0.5:
                choix["lon"] = (p["colonne"], 0.6)
                pris.add(p["colonne"])
    if "coordonnees" not in choix and not ("lat" in choix and "lon" in choix):
        for p in profils:  # « 12.37, -1.52 » ou « POINT(-1.52 12.37) » dans une colonne au nom quelconque
            if p["colonne"] not in pris and p["exemples"] and all(_coordonnees_texte(x) for x in p["exemples"][:3]):
                choix["coordonnees"] = (p["colonne"], 0.7)
                break
    return choix


# ---------------------------------------------------------------------------------------------- IA (Claude)

class AssociationIA(BaseModel):
    entite: Literal["signalements", "points_regroupement", "zones", "mixte"]
    colonne_type_entite: str | None = Field(None, description="Si mixte : colonne qui dit le type de chaque ligne.")
    id: str | None = None
    lat: str | None = None
    lon: str | None = None
    coordonnees: str | None = None
    nom: str | None = None
    lieu: str | None = None
    quartier: str | None = None
    type: str | None = None
    volume_m3: str | None = None
    poids_t: str | None = None
    unite_poids: Literal["t", "kg"] | None = None
    capacite_m3: str | None = None
    population: str | None = None
    menages: str | None = None
    date: str | None = None
    commentaire: str | None = None
    precision_m: str | None = None
    explication: str = Field(..., description="Une phrase en français pour le jury.")


SYSTEME_IA = """Tu prépares l'import d'un jeu de données inconnu dans un simulateur de collecte des déchets de
Ouagadougou (Burkina Faso). On te donne le nom du fichier et le profil de chaque colonne (exemples, plages).
Pour chaque champ canonique, indique le NOM EXACT de la colonne source qui lui correspond, ou null.
Entités possibles : signalements (dépotoirs sauvages, dépôts signalés), points_regroupement (points de collecte,
bacs, conteneurs : souvent une capacité), zones (zones de collecte, quartiers : souvent une population ou des
polygones), ou mixte (une colonne dit le type de chaque ligne). Latitude de Ouagadougou ≈ 12.2 à 12.6,
longitude ≈ -1.7 à -1.3. N'invente aucune colonne."""


def associer_ia(nom: str, table: Table, profils: list[dict]) -> tuple[AssociationIA | None, str]:
    geo = sum(g is not None for g in table.geometries)
    types = sorted({str((g or {}).get("type")) for g in table.geometries if g})
    consigne = json.dumps({"fichier": nom, "format": table.format, "lignes": len(table.lignes),
                           "geometries": {"nombre": geo, "types": types}, "colonnes": profils},
                          ensure_ascii=False, default=str)[:30_000]
    return llm.structurer(SYSTEME_IA, consigne, llm.schema_strict(AssociationIA), AssociationIA)


# ---------------------------------------------------------------------------------------------- normalisation

BBOX_OUAGA = (-1.75, 12.20, -1.30, 12.55)


def _coordonnees_texte(v: Any) -> tuple[float, float] | None:
    """« 12.37, -1.52 », « -1.52;12.37 », « POINT(-1.52 12.37) », « 12°22'N 1°31'W » → (lon, lat)."""
    if _vide(v):
        return None
    t = str(v).strip()
    m = re.match(r"(?i)^\s*point\s*z?\s*\(\s*(-?[\d.]+)\s+(-?[\d.]+)", t)
    if m:
        return _ordonner(float(m.group(1)), float(m.group(2)))
    dms = re.findall(r"(\d+)\s*°\s*(\d+)?\s*'?\s*([\d.]+)?\s*\"?\s*([NSEWO])", t, flags=re.IGNORECASE)
    if len(dms) == 2:
        vals = {}
        for d, mi, se, h in dms:
            x = float(d) + float(mi or 0) / 60 + float(se or 0) / 3600
            vals[h.upper()] = -x if h.upper() in "SWO" else x
        lat = vals.get("N", vals.get("S"))
        lon = vals.get("E", vals.get("W", vals.get("O")))
        return (lon, lat) if lat is not None and lon is not None else None
    nombres = re.findall(r"-?\d+(?:[.,]\d+)?", t.replace(", ", " ").replace(",-", " -"))
    if len(nombres) >= 2:
        a, b = (float(x.replace(",", ".")) for x in nombres[:2])
        return _ordonner(a, b)
    return None


def _ordonner(a: float, b: float) -> tuple[float, float] | None:
    """Deux nombres → (lon, lat), quel que soit l'ordre, d'après l'emprise de Ouagadougou."""
    o, s, e, n = BBOX_OUAGA
    if s - 1 <= b <= n + 1 and o - 1 <= a <= e + 1:
        return a, b
    if s - 1 <= a <= n + 1 and o - 1 <= b <= e + 1:
        return b, a
    if abs(a) <= 180 and abs(b) <= 90:
        return a, b
    if abs(b) <= 180 and abs(a) <= 90:
        return b, a
    return None


def _utm(x: float, y: float) -> tuple[float, float] | None:
    """UTM 30N (EPSG:32630), courant dans les données de Ouagadougou : x ≈ 650 000, y ≈ 1 370 000."""
    if not (100_000 <= x <= 900_000 and 1_000_000 <= y <= 1_700_000):
        return None
    from pyproj import Transformer

    lon, lat = Transformer.from_crs(32630, 4326, always_xy=True).transform(x, y)
    return lon, lat


def _date(v: Any) -> datetime | None:
    if _vide(v):
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=UTC)
    if hasattr(v, "to_pydatetime"):
        d = v.to_pydatetime()
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    t = str(v).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d",
                "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%m/%d/%Y"):
        try:
            d = datetime.strptime(t.replace("Z", "+0000"), fmt)
            return d if d.tzinfo else d.replace(tzinfo=UTC)
        except ValueError:
            continue
    n = _nombre(t)
    if n and 1e9 < n < 1e13:  # horodatage Unix (s ou ms)
        return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, UTC)
    return None


def _type_depot(v: Any) -> str:
    t = normaliser(v or "")
    for cle, mots in TYPES_DEPOT.items():
        if any(m in t.split() or (len(m) > 4 and m in t) for m in mots):
            return cle
    return "autre" if t else "mixte"


def _classe_volume(m3: float | None, texte: Any, params: Parametres) -> str:
    t = normaliser(texte or "")
    for classe in ("sac", "brouette", "charrette", "camion"):
        if classe in t:
            return classe
    if m3 is None:
        return "brouette"
    seuils = params.signalements.volume_m3
    # Classe la plus proche (échelle logarithmique) : 0,05 / 0,3 / 1 / 6 m³ par défaut.
    return min(seuils, key=lambda c: abs(math.log(max(m3, 1e-3)) - math.log(max(seuils[c], 1e-3))))


# ---------------------------------------------------------------------------------------------- pipeline

@dataclass
class Rapport:
    fichier: str
    format: str = ""
    lisible: bool = True
    lignes: int = 0
    entite: str = ""
    association: list[dict] = field(default_factory=list)
    methode: str = "regles"
    remarque_ia: str = ""
    comptes: dict[str, int] = field(default_factory=lambda: dict.fromkeys(ENTITES, 0))
    bilan_signalements: dict[str, int] = field(default_factory=dict)
    geocodes: int = 0
    ignores: int = 0
    anomalies: list[dict] = field(default_factory=list)
    anomalies_par_type: dict[str, int] = field(default_factory=dict)
    avertissements: list[str] = field(default_factory=list)
    resume: str = ""
    duree_s: float = 0.0
    applique: bool = False

    def anomalie(self, ligne: int | None, genre: str, message: str) -> None:
        self.anomalies_par_type[genre] = self.anomalies_par_type.get(genre, 0) + 1
        if len(self.anomalies) < MAX_ANOMALIES:
            self.anomalies.append({"ligne": ligne, "type": genre, "message": message})


def importer(octets: bytes, nom: str, params: Parametres, cx: sqlite3.Connection, ingesteur: Any,
             zones: dict | None, plan: dict | None, appliquer: bool = True) -> dict[str, Any]:
    t0 = time.perf_counter()
    rapport = Rapport(fichier=nom)
    try:
        table = lire(octets, nom)
    except FichierIllisible as e:
        rapport.lisible = False
        rapport.resume = f"Fichier illisible : {e}. Rien n'a été modifié ; le simulateur et la carte continuent."
        rapport.duree_s = round(time.perf_counter() - t0, 2)
        return rapport.__dict__
    except Exception as e:  # noqa: BLE001 - un fichier piégé ne doit jamais faire tomber l'API
        rapport.lisible = False
        rapport.resume = f"Fichier illisible ({type(e).__name__}). Rien n'a été modifié."
        rapport.duree_s = round(time.perf_counter() - t0, 2)
        return rapport.__dict__
    rapport.format, rapport.lignes = table.format, len(table.lignes)
    rapport.avertissements.extend(table.avertissements)
    if not table.lignes:
        rapport.resume = "Fichier lu mais vide : aucune donnée à intégrer."
        return rapport.__dict__

    profils = profiler(table)
    regles = associer_regles(profils, table)
    ia, remarque = associer_ia(nom, table, profils)
    rapport.remarque_ia = remarque or (ia.explication if ia else "")
    association: dict[str, tuple[str, float, str]] = {k: (c, sc, "règles") for k, (c, sc) in regles.items()}
    if ia is not None:
        rapport.methode = "claude"
        for champ in CHAMPS:
            col = getattr(ia, champ, None)
            if col and col in table.colonnes:
                association[champ] = (col, 0.9, "IA")
            elif col:
                rapport.avertissements.append(f"Colonne « {col} » proposée par l'IA introuvable : ignorée.")
    rapport.association = [{"champ": k, "description": DESCRIPTIONS[k], "colonne": c, "confiance": sc, "methode": m}
                           for k, (c, sc, m) in sorted(association.items())]

    entite_fichier = _entite(nom, table, association, ia)
    col_entite = (ia.colonne_type_entite if ia and ia.colonne_type_entite in table.colonnes else None) or \
        (association.get("type", (None,))[0] if entite_fichier == "mixte" else None)
    rapport.entite = entite_fichier
    gaz = Gazetier(zones, plan)
    unite_kg = (ia.unite_poids == "kg") if ia and ia.unite_poids else _en_kg(association, profils)

    sigs, points, zones_ok = [], [], []
    for i, (ligne, geom) in enumerate(zip(table.lignes, table.geometries, strict=True)):
        try:
            entite = _entite_ligne(ligne, col_entite) if col_entite else entite_fichier
            if entite == "mixte":
                entite = "signalements"
            rec = _normaliser(i, ligne, geom, association, gaz, params, rapport, unite_kg, entite)
            if rec is None:
                rapport.ignores += 1
                continue
            {"signalements": sigs, "points_regroupement": points, "zones": zones_ok}[entite].append(rec)
        except Exception as e:  # noqa: BLE001 - une ligne piégée est écartée, les autres passent
            rapport.ignores += 1
            rapport.anomalie(i + 1, "ligne illisible", f"{type(e).__name__} : {str(e)[:120]}")

    source = Path(nom).name
    if appliquer:
        rapport.bilan_signalements = _integrer_signalements(sigs, ingesteur, source, params, rapport)
        _integrer_points(cx, points, source)
        _integrer_zones(cx, zones_ok, source)
        rapport.applique = True
    rapport.comptes = {"signalements": len(sigs), "points_regroupement": len(points), "zones": len(zones_ok)}
    rapport.resume = _resume(rapport, appliquer)
    rapport.duree_s = round(time.perf_counter() - t0, 2)
    return rapport.__dict__


def _en_kg(association: dict, profils: list[dict]) -> bool:
    if "poids_t" not in association:
        return False
    col = association["poids_t"][0]
    if "kg" in normaliser(col).split() or normaliser(col).endswith("kg"):
        return True
    p = next((x for x in profils if x["colonne"] == col), None)
    return bool(p and p["max"] and p["max"] > 200)  # un dépôt de plus de 200 t est improbable : c'est des kg


def _entite(nom: str, table: Table, association: dict, ia: AssociationIA | None) -> str:
    if ia is not None:
        return ia.entite
    geoms = [g for g in table.geometries if g]
    if geoms and sum(g.get("type") in ("Polygon", "MultiPolygon") for g in geoms) > len(geoms) / 2:
        return "zones"
    indices = normaliser(nom) + " " + " ".join(normaliser(c) for c in table.colonnes)
    scores = {e: sum(1 for m in mots if re.search(rf"\b{re.escape(m)}\b", indices)) for e, mots in MOTS_ENTITES.items()}
    if "capacite_m3" in association:
        scores["points_regroupement"] += 3
    if "population" in association or "menages" in association:
        scores["zones"] += 3
    if {"volume_m3", "poids_t", "date"} & set(association):
        scores["signalements"] += 2
    if "type" in association:  # une colonne « type » dont les valeurs nomment des entités → fichier mixte
        col = association["type"][0]
        vals = {_entite_ligne(r, col) for r in table.lignes[:200]}
        if len(vals - {"mixte"}) >= 2:
            return "mixte"
    meilleur = max(scores, key=scores.get)
    return meilleur if scores[meilleur] > 0 else "signalements"


def _entite_ligne(ligne: dict, col: str) -> str:
    v = normaliser(ligne.get(col) or "")
    for entite in ("points_regroupement", "zones", "signalements"):
        if any(re.search(rf"\b{re.escape(m)}\b", v) for m in MOTS_ENTITES[entite]):
            return entite
    return "mixte"


def _val(ligne: dict, association: dict, champ: str) -> Any:
    if champ not in association:
        return None
    v = ligne.get(association[champ][0])
    return None if _vide(v) else v


def _normaliser(i: int, ligne: dict, geom: dict | None, association: dict, gaz: Gazetier, params: Parametres,
                rapport: Rapport, unite_kg: bool, entite: str) -> dict | None:
    n = i + 1
    nom = _val(ligne, association, "nom")
    rec: dict[str, Any] = {"ligne": n, "id_source": _val(ligne, association, "id"), "nom": str(nom) if nom else None}

    # Position : géométrie, colonnes lat/lon, colonne combinée, UTM, sinon géocodage.
    lon = lat = None
    precision = _nombre(_val(ligne, association, "precision_m"))
    geocode = False
    if geom and geom.get("type") in ("Polygon", "MultiPolygon") and entite == "zones":
        rec["geometrie"] = geom
    if geom and geom.get("coordinates") is not None:
        try:
            from shapely.geometry import shape

            c = shape(geom).representative_point()
            lon, lat = float(c.x), float(c.y)
        except Exception:  # noqa: BLE001
            rapport.anomalie(n, "géométrie invalide", "Géométrie illisible : position recherchée ailleurs")
    if lon is None:
        x, y = _nombre(_val(ligne, association, "lon")), _nombre(_val(ligne, association, "lat"))
        if x is not None and y is not None:
            ordre = _ordonner(x, y) or _utm(x, y) or _utm(y, x)
            if ordre and (ordre[0], ordre[1]) == (y, x):
                rapport.anomalie(n, "coordonnées inversées", "Latitude et longitude inversées : corrigées")
            if ordre:
                lon, lat = ordre
    if lon is None and _val(ligne, association, "coordonnees") is not None:
        c = _coordonnees_texte(_val(ligne, association, "coordonnees"))
        if c:
            lon, lat = c
    o, s, e, nn = BBOX_OUAGA
    hors_zone = lon is not None and not (o - 0.3 <= lon <= e + 0.3 and s - 0.3 <= lat <= nn + 0.3)
    if hors_zone and entite != "signalements":  # un signalement hors zone va au circuit commun (rejet avec motif)
            rapport.anomalie(n, "hors Ouagadougou", f"Position ({lat:.4f}, {lon:.4f}) hors de la commune : ligne écartée")
            return None
    if lon is None:
        for champ in ("lieu", "quartier", "nom"):
            texte = _val(ligne, association, champ)
            lieu = gaz.chercher(str(texte)) if texte else None
            if lieu:
                lon, lat, precision, geocode = lieu.lon, lieu.lat, max(lieu.precision_m, 100.0), True
                rapport.geocodes += 1
                rapport.anomalie(n, "géocodé", f"Sans coordonnées : « {texte} » → {lieu.nom} (± {lieu.precision_m:.0f} m)")
                break
    if lon is None:
        rapport.anomalie(n, "position absente", "Ni coordonnées ni lieu reconnu : ligne écartée")
        return None
    rec.update(lon=round(lon, 7), lat=round(lat, 7), precision_m=precision, geocode=geocode)
    quartier = _val(ligne, association, "quartier")
    rec["zone"] = str(quartier) if quartier else None

    if entite == "signalements":
        volume = _nombre(_val(ligne, association, "volume_m3"))
        poids = _nombre(_val(ligne, association, "poids_t"))
        if volume is None and poids is not None:
            tonnes = poids / 1000 if unite_kg else poids
            volume = tonnes * 1000 / params.dechets.densite_kg_m3
        if volume is not None and volume < 0:
            rapport.anomalie(n, "valeur aberrante", f"Volume négatif ({volume}) : ignoré")
            volume = None
        rec["volume_m3"] = volume
        rec["volume_classe"] = _classe_volume(volume, _val(ligne, association, "volume_m3"), params)
        rec["type_depot"] = _type_depot(_val(ligne, association, "type"))
        d = _date(_val(ligne, association, "date"))
        if _val(ligne, association, "date") is not None and d is None:
            rapport.anomalie(n, "date illisible", f"Date « {_val(ligne, association, 'date')} » illisible : date d'import")
        rec["date"] = d
        com = _val(ligne, association, "commentaire")
        rec["commentaire"] = str(com)[:400] if com else ""
    elif entite == "points_regroupement":
        cap = _nombre(_val(ligne, association, "capacite_m3"))
        if cap is not None and (cap <= 0 or cap > 5000):
            rapport.anomalie(n, "valeur aberrante", f"Capacité {cap} m³ improbable : capacité par défaut")
            cap = None
        rec["capacite_m3"] = cap
    else:
        pop = _nombre(_val(ligne, association, "population"))
        men = _nombre(_val(ligne, association, "menages"))
        if pop is None and men is not None:
            pop = men * params.population.taille_menage
        if pop is not None and pop < 0:
            rapport.anomalie(n, "valeur aberrante", f"Population négative ({pop}) : ignorée")
            pop = None
        rec["population"], rec["menages"] = pop, men
    return rec


def _integrer_signalements(sigs: list[dict], ingesteur: Any, source: str, params: Parametres,
                           rapport: Rapport) -> dict[str, int]:
    """Même circuit que la PWA : contrôles, pièges, doublons, file Laabal. Rien ne contourne la vérification."""
    bilan: dict[str, int] = {}
    appareil = str(uuid.uuid5(ESPACE_NOMS, f"import:{source}"))
    maintenant = datetime.now(UTC)
    for r in sigs:
        brut_id = str(r["id_source"]) if r["id_source"] is not None else None
        try:
            ident = str(uuid.UUID(brut_id)) if brut_id else None
        except ValueError:
            ident = None
        ident = ident or str(uuid.uuid5(ESPACE_NOMS, f"{source}:{brut_id or r['ligne']}:{r['lon']}:{r['lat']}"))
        cree = r["date"] or maintenant
        if cree > maintenant:
            rapport.anomalie(r["ligne"], "date future", "Date dans le futur : signalée par le circuit de contrôle")
        precision = r["precision_m"] if r["precision_m"] and r["precision_m"] > 0 else (500.0 if r["geocode"] else 15.0)
        commentaire = (f"[Import {source}{' · géocodé' if r['geocode'] else ''}] " + (r["commentaire"] or "")).strip()
        feature = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                   "properties": {"schema_version": 1, "id": ident, "cree_le": cree.isoformat().replace("+00:00", "Z"),
                                  "appareil": appareil, "type_depot": r["type_depot"], "volume": r["volume_classe"],
                                  "precision_m": min(float(precision), 100_000.0), "commentaire": commentaire[:500],
                                  "origine": "terrain"}}
        code, rep = ingesteur.recevoir(feature, canal="import_geojson", source=f"import IA : {source}",
                                       index=r["ligne"] - 1)
        cle = getattr(rep, "statut", None) or getattr(rep, "code", None) or str(code)
        cle = getattr(cle, "value", cle)
        bilan[str(cle)] = bilan.get(str(cle), 0) + 1
        if code not in (200, 201):
            rapport.anomalie(r["ligne"], "rejet du circuit", str(getattr(rep, "message", cle))[:160])
    return bilan


def _maintenant() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _integrer_points(cx: sqlite3.Connection, points: list[dict], source: str) -> None:
    cx.executescript(SCHEMA_IMPORTS)
    for r in points:
        ident = f"{source}:{r['id_source'] or r['ligne']}"
        nom = r["nom"] or f"Point importé {r['id_source'] or r['ligne']}"
        cx.execute("""INSERT INTO imports_points (id, nom, lon, lat, capacite_m3, zone, source, importe_le, precision_m, geocode)
                      VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET nom=excluded.nom, lon=excluded.lon,
                      lat=excluded.lat, capacite_m3=excluded.capacite_m3, zone=excluded.zone, importe_le=excluded.importe_le,
                      precision_m=excluded.precision_m, geocode=excluded.geocode""",
                   (ident, nom, r["lon"], r["lat"], r.get("capacite_m3"), r.get("zone"), source, _maintenant(),
                    r.get("precision_m"), int(r["geocode"])))


def _integrer_zones(cx: sqlite3.Connection, zones: list[dict], source: str) -> None:
    cx.executescript(SCHEMA_IMPORTS)
    for r in zones:
        ident = f"{source}:{r['id_source'] or r['ligne']}"
        geom = r.get("geometrie") or {"type": "Point", "coordinates": [r["lon"], r["lat"]]}
        cx.execute("""INSERT INTO imports_zones (id, nom, population, menages, geometrie, lon, lat, source, importe_le)
                      VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET nom=excluded.nom,
                      population=excluded.population, menages=excluded.menages, geometrie=excluded.geometrie,
                      lon=excluded.lon, lat=excluded.lat, importe_le=excluded.importe_le""",
                   (ident, r["nom"] or r.get("zone") or f"Zone {r['id_source'] or r['ligne']}", r.get("population"),
                    r.get("menages"), json.dumps(geom), r["lon"], r["lat"], source, _maintenant()))


def _resume(r: Rapport, applique: bool) -> str:
    morceaux = [f"{n} {LIBELLES[e]}" for e, n in r.comptes.items() if n]
    if not morceaux:
        return (f"Fichier lu ({r.lignes} lignes) mais aucune ligne exploitable : voir les anomalies. "
                "Le simulateur et la carte ne sont pas modifiés.")
    verbe = "reconnus et intégrés" if applique else "reconnus (aperçu, rien d'intégré)"
    texte = f"Données ingérées avec succès : {' et '.join([', '.join(morceaux[:-1]), morceaux[-1]] if len(morceaux) > 1 else morceaux)} {verbe}."
    if applique and r.comptes["signalements"]:
        verif = r.bilan_signalements.get("a_verifier", 0)
        rejets = sum(v for k, v in r.bilan_signalements.items() if k not in ("a_verifier", "recu", "confirme"))
        texte += f" Signalements : {verif} en file Laabal" + (f", {rejets} rejetés avec motif" if rejets else "") + "."
    if r.geocodes:
        texte += f" {r.geocodes} position(s) géocodée(s) à partir d'un nom de lieu (approximatives, à vérifier)."
    if r.ignores:
        texte += f" {r.ignores} ligne(s) écartée(s), détaillées ci-dessous."
    return texte


# ---------------------------------------------------------------------------------------------- lecture des imports

def donnees_importees(cx: sqlite3.Connection) -> dict[str, Any]:
    cx.executescript(SCHEMA_IMPORTS)
    feats = []
    for r in cx.execute("SELECT * FROM imports_points ORDER BY importe_le DESC"):
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                      "properties": {"couche": "points_regroupement", "id": r["id"], "nom": r["nom"],
                                     "capacite_m3": r["capacite_m3"], "zone": r["zone"], "source": r["source"],
                                     "geocode": bool(r["geocode"]), "origine": "terrain"}})
    for r in cx.execute("SELECT * FROM imports_zones ORDER BY importe_le DESC"):
        feats.append({"type": "Feature", "geometry": json.loads(r["geometrie"]),
                      "properties": {"couche": "zones", "id": r["id"], "nom": r["nom"], "population": r["population"],
                                     "menages": r["menages"], "source": r["source"], "origine": "terrain"}})
    return {"type": "FeatureCollection", "features": feats}


def points_pour_plan(cx: sqlite3.Connection) -> list[dict[str, Any]]:
    """Points de regroupement importés, au format `points_regroupement.existants` des paramètres."""
    cx.executescript(SCHEMA_IMPORTS)
    return [{"nom": r["nom"][:80], "lon": r["lon"], "lat": r["lat"], "note": f"importé ({r['source']})"}
            for r in cx.execute("SELECT nom, lon, lat, source FROM imports_points")]


def vider(cx: sqlite3.Connection) -> dict[str, int]:
    cx.executescript(SCHEMA_IMPORTS)
    n = {"points_regroupement": cx.execute("DELETE FROM imports_points").rowcount,
         "zones": cx.execute("DELETE FROM imports_zones").rowcount}
    return n

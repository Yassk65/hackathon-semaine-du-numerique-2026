"""Géocodage approximatif hors ligne sur Ouagadougou : un nom de lieu → une position et sa précision.

Gazetier construit sans service distant, à partir des instantanés OpenStreetMap (ODbL) :
- quartiers et secteurs (data/snapshots/quartiers_*.geojson) : précision ≈ 800 m ;
- marchés, écoles, centres de santé (lieux_*.geojson) : ≈ 150 m ;
- zones du plan (arrondissements) et points de regroupement : centre de la zone (≈ 2 km) ou point exact.

Une position géocodée n'est jamais présentée comme une mesure : sa précision part avec elle, et un
signalement géocodé passe « à vérifier » dans le circuit commun.
"""

from __future__ import annotations

import difflib
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from app import config

PRECISIONS = {"lieu": 150.0, "quartier": 800.0, "zone": 2000.0, "point": 30.0}
MOTS_VIDES = {"le", "la", "les", "de", "du", "des", "d", "l", "a", "au", "aux", "pres", "vers", "sur", "dans", "en",
              "quartier", "q", "zone", "cote", "secteur", "arrondissement", "ville", "proche", "devant"}


def normaliser(texte: str) -> str:
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _mots(texte: str) -> list[str]:
    return [m for m in normaliser(texte).split() if m not in MOTS_VIDES and len(m) > 1]


@dataclass(frozen=True)
class Lieu:
    nom: str
    lon: float
    lat: float
    genre: str  # lieu, quartier, zone, point
    categorie: str = ""  # marketplace, school…

    @property
    def precision_m(self) -> float:
        return PRECISIONS.get(self.genre, 1000.0)


@lru_cache(maxsize=1)
def _osm() -> tuple[Lieu, ...]:
    lieux: list[Lieu] = []
    for motif, genre in (("quartiers_*.geojson", "quartier"), ("lieux_*.geojson", "lieu")):
        fichiers = sorted(config.SNAPSHOTS_DIR.glob(motif))
        if not fichiers:
            continue
        for f in json.loads(fichiers[-1].read_text(encoding="utf-8"))["features"]:
            p, g = f.get("properties") or {}, f.get("geometry") or {}
            if g.get("type") != "Point" or not p.get("name"):
                continue
            lon, lat = g["coordinates"][:2]
            lieux.append(Lieu(str(p["name"]), float(lon), float(lat), genre, str(p.get("amenity") or p.get("place") or "")))
    return tuple(lieux)


class Gazetier:
    def __init__(self, zones: dict | None = None, plan: dict | None = None) -> None:
        self.lieux: list[Lieu] = list(_osm())
        for f in (zones or {}).get("features", []):
            centre = _centre(f.get("geometry") or {})
            if centre and f.get("properties", {}).get("nom"):
                self.lieux.append(Lieu(str(f["properties"]["nom"]), *centre, "zone"))
        for p in (plan or {}).get("points", []):
            self.lieux.append(Lieu(str(p["id"]), float(p["lon"]), float(p["lat"]), "point"))
        self.index = [(normaliser(l.nom), set(_mots(l.nom)), l) for l in self.lieux]

    def chercher(self, texte: str, categorie: str | None = None) -> Lieu | None:
        """Meilleure correspondance pour un nom (« marché de Cissin », « Tampouy », « Baskuy »…)."""
        cible = normaliser(texte)
        if not cible:
            return None
        candidats = [(n, m, l) for n, m, l in self.index if not categorie or l.categorie == categorie]
        for n, _, l in candidats:  # 1. nom exact
            if n == cible:
                return l
        mots = set(_mots(texte))
        meilleur, score_max = None, 0.0
        for n, mots_lieu, l in candidats:  # 2. mots du lieu tous présents dans le texte (ou l'inverse)
            if not mots_lieu or not mots:
                continue
            commun = len(mots & mots_lieu)
            score = commun / len(mots_lieu) if commun == len(mots_lieu) else commun / max(len(mots), len(mots_lieu)) * 0.8
            # À égalité, le lieu le plus précis (un marché plutôt que tout un quartier).
            score += 0.01 * (l.genre == "lieu")
            if score > score_max:
                meilleur, score_max = l, score
        if meilleur and score_max >= 0.75:
            return meilleur
        noms = [n for n, _, _ in candidats]  # 3. orthographe approchée (« Tanghin » / « Tangin »)
        proches = difflib.get_close_matches(cible, noms, n=1, cutoff=0.82)
        for mot in mots if not proches else []:
            proches = difflib.get_close_matches(mot, noms, n=1, cutoff=0.88)
            if proches:
                break
        if proches:
            return next(l for n, _, l in candidats if n == proches[0])
        return meilleur if score_max >= 0.5 else None

    def plus_proche(self, lon: float, lat: float, categorie: str) -> Lieu | None:
        choix = [l for l in self.lieux if l.categorie == categorie]
        return min(choix, key=lambda l: (l.lon - lon) ** 2 + (l.lat - lat) ** 2) if choix else None


def _centre(geometrie: dict) -> tuple[float, float] | None:
    try:
        from shapely.geometry import shape

        c = shape(geometrie).representative_point()
        return float(c.x), float(c.y)
    except Exception:  # noqa: BLE001 - une géométrie illisible ne doit pas casser le gazetier
        return None

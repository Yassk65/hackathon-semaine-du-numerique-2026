"""Console d'événements en langage naturel : un texte libre → des actions typées → des événements datés.

« Il pleut très fort sur le secteur 15, le camion #3 est en panne et 50 m³ de déchets sont signalés près du
marché » donne :
- les ACTIONS (format d'échange, en anglais comme dans la spécification) : weather_impact, incidents,
  waste_signals ;
- puis les ÉVÉNEMENTS exécutables par la simulation (EvenementSim), après résolution des noms : secteur →
  zone du plan, « camion #3 » → identifiant de la flotte, « marché de Cissin » → coordonnées (gazetier OSM).

Deux interprètes : Claude (sortie structurée) si disponible, sinon des règles locales en français. Rien
n'est appliqué ici : l'utilisateur voit l'aperçu et confirme l'injection.
"""

from __future__ import annotations

import math
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.ai import llm
from app.ai.geocodage import Gazetier, Lieu, normaliser
from app.params.models import EvenementSim, Parametres

DUREE_DEFAUT_J = 3
POPULATION_QUARTIER_DEFAUT = 10_000
CHIFFRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
            "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "quinze": 15, "vingt": 20}


# ---------------------------------------------------------------------------------------------- format d'échange

class ImpactMeteo(BaseModel):
    sector: str | None = Field(None, description="Secteur, quartier ou zone touché ; null = toute la ville.")
    condition: Literal["heavy_rain", "rain", "flood", "storm"]
    speed_factor: float = Field(..., ge=0.1, le=1.0, description="Vitesse des camions (1 = normale).")
    start_day: int | None = Field(None, ge=1)
    duration_days: int | None = Field(None, ge=1, le=120)


class Incident(BaseModel):
    type: Literal["truck_failure", "new_district", "report_spike"]
    truck_id: str | None = Field(None, description="truck_failure : identifiant cité (ex. CAM-03), sinon null.")
    count: int | None = Field(None, ge=1, le=100, description="truck_failure : nombre de camions si pas d'identifiant.")
    status: str | None = Field(None, description="truck_failure : out_of_service…")
    duration_days: int | None = Field(None, ge=1, le=120)
    name: str | None = Field(None, description="new_district : nom ou lieu du quartier.")
    population: int | None = Field(None, ge=1, le=2_000_000)
    factor: float | None = Field(None, ge=1, le=50, description="report_spike : multiplicateur des signalements.")
    start_day: int | None = Field(None, ge=1)


class SignalDechets(BaseModel):
    location_name: str = Field(..., description="Lieu cité (marché, école, quartier, carrefour…).")
    sector: str | None = None
    volume_m3: float = Field(..., gt=0, le=10_000)
    waste_type: str | None = None
    start_day: int | None = Field(None, ge=1)


class Actions(BaseModel):
    weather_impact: ImpactMeteo | None = None
    incidents: list[Incident] = Field(default_factory=list)
    waste_signals: list[SignalDechets] = Field(default_factory=list)
    unrecognized: list[str] = Field(default_factory=list, description="Parties du texte non traduites en action.")


SYSTEME = """Tu traduis des consignes de terrain (en français, parfois approximatives) pour le simulateur de collecte
des déchets de Ouagadougou. Tu renvoies uniquement les actions explicitement décrites, sans en inventer.

- weather_impact : pluie, orage, inondation. speed_factor = vitesse des camions : pluie forte, orage ou inondation
  ≈ 0.4, pluie ≈ 0.7. sector = le secteur, quartier ou zone cité, tel qu'écrit (null si toute la ville).
- incidents : truck_failure (camion en panne : truck_id tel qu'écrit, ex. "CAM-03" pour « camion #3 », ou count
  pour « 4 camions »), new_district (nouveau quartier, lotissement : name, population), report_spike (afflux de
  signalements : factor).
- waste_signals : dépôts signalés avec un lieu et un volume. Convertis les tonnes en m³ (1 t ≈ 2,5 m³).
- start_day et duration_days seulement si le texte donne une date (« au jour 10 », « pendant 5 jours »,
  « demain » = jour actuel + 1) ; sinon null.
- unrecognized : les morceaux du texte que tu n'as pas pu traduire."""


# ---------------------------------------------------------------------------------------------- interprétation

def interpreter(texte: str) -> tuple[Actions, str, str]:
    """(actions, source « claude » ou « regles », remarque). Claude d'abord, règles locales en repli."""
    texte = texte.strip()[:2000]
    actions, raison = llm.structurer(SYSTEME, texte, llm.schema_strict(Actions), Actions)
    if actions is not None:
        return actions, "claude", ""
    return regles(texte), "regles", raison


def _nombre(mot: str) -> int | None:
    mot = mot.lower()
    if mot.isdigit():
        return int(mot)
    return CHIFFRES.get(mot)


NOMBRE = r"(\d+|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|quinze|vingt)"


def regles(texte: str) -> Actions:
    """Interprète local, sans réseau : expressions courantes du terrain, en français."""
    t = " ".join(texte.split())
    bas = normaliser(t)
    a = Actions()
    jour = _jour(bas)
    duree = _duree(bas)

    # Météo
    if re.search(r"\b(pluie|pleut|pluvieux|averse|orage|inond|crue|deluge)", bas):
        forte = re.search(r"\b(fort|forte|tres|torrentiel|diluvien|orage|inond|crue|deluge|violent)", bas)
        condition = "flood" if "inond" in bas or "crue" in bas else "storm" if "orage" in bas else \
            "heavy_rain" if forte else "rain"
        a.weather_impact = ImpactMeteo(sector=_lieu_meteo(t), condition=condition,
                                       speed_factor=0.4 if forte else 0.7, start_day=jour, duration_days=duree)

    # Pannes : « camion #3 », « camion n°12 », « CAM-03 », ou « 4 camions en panne »
    if re.search(r"\b(panne|hors service|immobilis|accident|casse|en reparation|garage)", bas):
        ids = re.findall(r"\b(?:camion|cam|benne|ampliroll|vehicule)\s*(?:n\s*o?|numero|#|-)?\s*(\d{1,3})\b", bas)
        for num in dict.fromkeys(ids):
            a.incidents.append(Incident(type="truck_failure", truck_id=f"CAM-{int(num):02d}", status="out_of_service",
                                        duration_days=duree, start_day=jour))
        if not ids:
            n = re.search(NOMBRE + r"\s+(?:de\s+nos\s+|des\s+)?(?:camions?|bennes?|vehicules?)", bas)
            a.incidents.append(Incident(type="truck_failure", count=_nombre(n.group(1)) if n else 1,
                                        status="out_of_service", duration_days=duree, start_day=jour))

    # Dépôts signalés : « 50 m3 de déchets près du marché de Cissin », « 3 tonnes d'ordures à Tampouy »
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(m3|m³|metres? cubes?|tonnes?|t)\b", t, flags=re.IGNORECASE):
        valeur = float(m.group(1).replace(",", "."))
        unite = m.group(2).lower()
        volume = valeur * 2.5 if unite.startswith("t") else valeur
        suite = t[m.end():]
        lieu = re.search(r"\b(?:pr[eè]s d[eu']s?|au|a|à|devant|derri[eè]re|vers|sur|dans|au niveau d[eu'])\s*(?:l[ae']\s*)?"
                         r"([^,.;]+?)(?=\s+(?:et|mais|puis|le|la|les|des|depuis|ce|cet)\b|[,.;]|$)", suite, flags=re.IGNORECASE)
        nom = lieu.group(1).strip() if lieu else "lieu non précisé"
        a.waste_signals.append(SignalDechets(location_name=nom, volume_m3=round(volume, 2), start_day=jour))

    # Nouveau quartier
    if re.search(r"\b(nouveau quartier|nouvelle cite|lotissement|nouvelle zone|extension)", bas):
        pop = re.search(r"(\d[\d\s.]*)\s*(?:habitants|hab|personnes|residents)", bas)
        population = int(re.sub(r"\D", "", pop.group(1))) if pop else POPULATION_QUARTIER_DEFAUT
        nom = re.search(r"(?:quartier|cite|lotissement|zone|extension)\s+(?:de\s+|a\s+|vers\s+)?([a-z][a-z0-9\- ']+?)"
                        r"(?=\s+(?:de|avec|et|pour|qui)\b|[,.;]|$)", bas)
        a.incidents.append(Incident(type="new_district", name=nom.group(1).strip().title() if nom else None,
                                    population=population, start_day=jour))

    # Afflux de signalements
    if re.search(r"\b(afflux|pic|vague|explosion|beaucoup)\b.*\bsignalement", bas):
        f = re.search(r"(?:x|fois)\s*(\d+)|(\d+)\s*fois", bas)
        facteur = float(next(g for g in f.groups() if g)) if f else 3.0
        a.incidents.append(Incident(type="report_spike", factor=min(facteur, 50), duration_days=duree, start_day=jour))

    if not (a.weather_impact or a.incidents or a.waste_signals):
        a.unrecognized.append(t)
    return a


def _jour(bas: str) -> int | None:
    m = re.search(r"\bjour\s*(\d{1,3})\b", bas)
    if m:
        return int(m.group(1))
    m = re.search(r"\bdans\s+" + NOMBRE + r"\s+jours?\b", bas)
    return (1 + _nombre(m.group(1))) if m and _nombre(m.group(1)) else (2 if "demain" in bas else None)


def _duree(bas: str) -> int | None:
    m = re.search(r"\b(?:pendant|durant|pour)\s+" + NOMBRE + r"\s+(jours?|semaines?)\b", bas)
    if not m or not _nombre(m.group(1)):
        return None
    return _nombre(m.group(1)) * (7 if m.group(2).startswith("semaine") else 1)


def _lieu_meteo(texte: str) -> str | None:
    m = re.search(r"\b(secteur\s*\d+|arrondissement\s*\d+)", texte, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r"\b(?:sur|à|a|dans)\s+(?:le\s+|la\s+|les\s+)?(?:quartier\s+(?:de\s+)?|zone\s+(?:de\s+)?)?"
                  r"([A-ZÀ-Ý][\w'\- ]+?)(?=\s+(?:et|mais|le|la|les|depuis|ce|pendant|durant|pour|jusqu\w*|au|dès)\b"
                  r"|[,.;]|$)", texte)
    return m.group(1).strip() if m else None


# ---------------------------------------------------------------------------------------------- résolution

class Resolution(BaseModel):
    evenements: list[EvenementSim]
    lignes: list[str]  # une phrase lisible par perturbation détectée
    avertissements: list[str]


def resoudre(actions: Actions, params: Parametres, plan: dict | None, zones: dict | None, jour_defaut: int,
             horizon: int) -> Resolution:
    """Actions → événements de simulation, avec noms résolus (zones, camions, lieux). Signale tout repli."""
    g = Gazetier(zones, plan)
    evs: list[EvenementSim] = []
    lignes: list[str] = []
    alertes: list[str] = []
    noms_zones = sorted({str(p.get("zone")) for p in (plan or {}).get("points", []) if p.get("zone")})
    camions = [f"{t.type}-{i + 1:02d}" for t in params.flotte.types for i in range(t.disponibles)]

    def borner(j: int | None) -> int:
        return max(1, min(horizon, j or jour_defaut))

    def zone_de(nom: str | None) -> tuple[str | None, Lieu | None]:
        """Nom de secteur ou de lieu → zone du plan (celle du point de regroupement le plus proche)."""
        if not nom:
            return None, None
        cible = normaliser(nom)
        for z in noms_zones:
            if normaliser(z) == cible:
                return z, None
        lieu = g.chercher(nom)
        if lieu is None:
            return None, None
        if lieu.genre == "zone":
            return lieu.nom, lieu
        pts = (plan or {}).get("points", [])
        if not pts:
            return None, lieu
        proche = min(pts, key=lambda p: (p["lon"] - lieu.lon) ** 2 + (p["lat"] - lieu.lat) ** 2)
        return str(proche.get("zone")), lieu

    w = actions.weather_impact
    if w:
        debut = borner(w.start_day)
        fin = min(horizon, debut + (w.duration_days or DUREE_DEFAUT_J) - 1)
        zone, lieu = zone_de(w.sector)
        if w.sector and not zone:
            alertes.append(f"« {w.sector} » introuvable dans les zones du plan ni dans OSM : pluie appliquée à toute la ville.")
        libelle = {"heavy_rain": "Forte pluie", "rain": "Pluie", "flood": "Inondation", "storm": "Orage"}[w.condition]
        ou = f" sur {zone}" + (f" (via {lieu.nom})" if lieu and lieu.nom != zone else "") if zone else " sur toute la ville"
        evs.append(EvenementSim(type="pluies", jour=debut, fin=fin, secteur=zone, facteur_vitesse=w.speed_factor))
        lignes.append(f"{libelle}{ou}, jours {debut} à {fin} : camions à {round(w.speed_factor * 100)} % de leur vitesse, "
                      "points en bas-fond inaccessibles")

    for inc in actions.incidents:
        debut = borner(inc.start_day)
        if inc.type == "truck_failure":
            duree = inc.duration_days or DUREE_DEFAUT_J
            ident = _camion(inc.truck_id, camions) if inc.truck_id else None
            if inc.truck_id and not ident:
                alertes.append(f"Camion « {inc.truck_id} » inconnu dans la flotte : un camion au hasard est immobilisé.")
            evs.append(EvenementSim(type="panne", jour=debut, duree_jours=duree, camions_ids=[ident] if ident else None,
                                    camions=None if ident else (inc.count or 1)))
            qui = ident or f"{inc.count or 1} camion(s)"
            lignes.append(f"Panne : {qui} hors service du jour {debut} pendant {duree} jours")
        elif inc.type == "new_district":
            zone, lieu = zone_de(inc.name)
            centre = (lieu.lon, lieu.lat) if lieu else _centre_ville(plan)
            if inc.name and not lieu:
                alertes.append(f"Lieu « {inc.name} » non trouvé : quartier placé en périphérie du centre.")
                centre = (centre[0] + 0.03, centre[1] + 0.03)
            pop = inc.population or POPULATION_QUARTIER_DEFAUT
            r = 0.0045
            poly = [(centre[0] - r, centre[1] - r), (centre[0] + r, centre[1] - r), (centre[0] + r, centre[1] + r),
                    (centre[0] - r, centre[1] + r)]
            nom = f"Nouveau quartier ({inc.name or 'console'})"
            evs.append(EvenementSim(type="nouveau_quartier", jour=debut, nom=nom, population=pop, polygone=poly,
                                    equipement_routier=0.5))
            lignes.append(f"Nouveau quartier « {inc.name or 'sans nom'} » ({pop:,} hab.) au jour {debut}".replace(",", " "))
        else:
            duree = inc.duration_days or 7
            fin = min(horizon, debut + duree - 1)
            facteur = inc.factor or 3.0
            evs.append(EvenementSim(type="pic_signalements", jour=debut, fin=fin, facteur=facteur))
            lignes.append(f"Afflux de signalements × {facteur:g} du jour {debut} au jour {fin}")

    generiques = {"marche": "marketplace", "ecole": "school", "hopital": "hospital", "dispensaire": "clinic",
                  "clinique": "clinic", "csps": "clinic", "centre de sante": "clinic"}
    repere_meteo = zone_de(w.sector)[1] if w and w.sector else None
    for sig in actions.waste_signals:
        debut = borner(sig.start_day)
        cle = normaliser(sig.location_name)
        lieu = None
        if cle in generiques:  # « près du marché » sans nom : le plus proche du lieu cité, sinon du centre-ville
            repere = (zone_de(sig.sector)[1] if sig.sector else None) or repere_meteo
            base = repere or Lieu("centre-ville", *_centre_ville(plan), "zone")
            lieu = g.plus_proche(base.lon, base.lat, generiques[cle])
            if lieu:
                alertes.append(f"« {sig.location_name} » sans nom : « {lieu.nom} » retenu (le plus proche "
                               f"{'du lieu cité' if repere else 'du centre-ville'}), à confirmer.")
        elif sig.location_name != "lieu non précisé":
            lieu = g.chercher(sig.location_name)
        if lieu is None and sig.sector:
            lieu = g.chercher(sig.sector)
        if lieu is None and "march" in normaliser(sig.location_name):
            zone, repere = zone_de(sig.sector) if sig.sector else (None, None)
            base = repere or (Lieu("centre", *_centre_ville(plan), "zone"))
            lieu = g.plus_proche(base.lon, base.lat, "marketplace")
            if lieu:
                alertes.append(f"« {sig.location_name} » : marché le plus proche retenu ({lieu.nom}).")
        if lieu is None:
            alertes.append(f"Lieu « {sig.location_name} » introuvable : dépôt de {sig.volume_m3:g} m³ ignoré "
                           "(préciser un quartier, un marché ou une école).")
            continue
        evs.append(EvenementSim(type="depotoir", jour=debut, lon=lieu.lon, lat=lieu.lat, volume_m3=sig.volume_m3,
                                nom=lieu.nom))
        lignes.append(f"Dépotoir de {sig.volume_m3:g} m³ signalé à {lieu.nom} (± {lieu.precision_m:.0f} m) au jour "
                      f"{debut} : vérification Laabal avant tout camion")

    for reste in actions.unrecognized:
        alertes.append(f"Non compris : « {reste[:160]} »")
    return Resolution(evenements=evs, lignes=lignes, avertissements=alertes)


def _camion(ident: str, camions: list[str]) -> str | None:
    """« CAM-03 », « camion 3 », « benne_tasseuse-03 », « ampliroll 2 » → identifiant de la flotte."""
    brut = normaliser(ident)
    for c in camions:
        if normaliser(c) == brut:
            return c
    num = re.search(r"(\d+)", brut)
    if not num:
        return None
    n = int(num.group(1))
    for prefixe in ("benne", "ampliroll"):
        if prefixe in brut:
            choix = [c for c in camions if c.startswith(prefixe)]
            return choix[n - 1] if 0 < n <= len(choix) else None
    return camions[n - 1] if 0 < n <= len(camions) else None  # numéro dans l'ordre de la flotte


def _centre_ville(plan: dict | None) -> tuple[float, float]:
    pts = (plan or {}).get("points", [])
    if not pts:
        return -1.5197, 12.3714
    return (math.fsum(p["lon"] for p in pts) / len(pts), math.fsum(p["lat"] for p in pts) / len(pts))

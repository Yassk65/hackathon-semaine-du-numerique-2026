"""8.5 — Diagnostic de crise DÉTERMINISTE (analyse des causes, avant toute ré-optimisation).

Pourquoi le plan se dégrade, en chiffres : capacité de flotte perdue, points isolés par le réseau,
allongement des trajets en saison des pluies, saturation des points, budget, quartier ajouté.
Aucun modèle de langage : chaque phrase est calculée, donc vérifiable devant le jury.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.domain import Saison
from app.geo.reseau import NON_REVETU, Reseau
from app.params.loader import charger
from app.params.models import Parametres

ORDRE = {"critique": 0, "serieux": 1, "attention": 2, "info": 3}


def _constat(code: str, gravite: str, titre: str, message: str, **chiffres: Any) -> dict[str, Any]:
    return {"code": code, "gravite": gravite, "titre": titre, "message": message, "chiffres": chiffres}


def _fmt(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def diagnostiquer(plan: dict, params: Parametres, reseau: Reseau | None = None,
                  reference: Parametres | None = None) -> dict[str, Any]:
    reference = reference or charger()
    i = plan["indicateurs"]
    n_jours = max(1, len(plan.get("jours", [])))
    constats: list[dict] = []

    # ---------------------------------------------------------------- flotte
    dispo, dispo_ref = params.flotte.disponibles, reference.flotte.disponibles
    utilises = max(i.get("camions_utilises_max", 0), 1)
    t_par_camion = i["collecte_t_j"] / utilises if i.get("collecte_t_j") else 0.0
    if dispo < dispo_ref:
        perte = (dispo_ref - dispo) * t_par_camion
        constats.append(_constat(
            "FLOTTE_REDUITE", "critique" if dispo < 0.8 * dispo_ref else "serieux", "Rupture de capacité de la flotte",
            f"−{dispo_ref - dispo} camions ({dispo}/{dispo_ref} disponibles) = −{_fmt(perte)} t/jour de capacité "
            f"de collecte (≈ {_fmt(t_par_camion, 1)} t par camion et par jour dans ce plan).",
            camions_perdus=dispo_ref - dispo, capacite_perdue_t_j=round(perte, 1)))
    reserve = dispo - i.get("camions_utilises_max", 0)
    if reserve <= 0 and dispo > 0:
        constats.append(_constat(
            "SANS_RESERVE", "serieux", "Aucun camion de réserve",
            f"Les {dispo} camions disponibles sont tous engagés : chaque nouvelle panne "
            f"(taux {params.flotte.taux_panne_journalier:.0%}/jour) laisse une tournée non assurée.",
            reserve=reserve))

    abandons = [n for n in plan.get("non_servis", []) if "charge_non_collectee_t" in n]
    if abandons:
        tonnes = sum(n["charge_non_collectee_t"] for n in abandons) / n_jours
        points = len({n.get("id") for n in abandons})
        constats.append(_constat(
            "COLLECTE_INCOMPLETE", "critique" if tonnes > 0.15 * max(i["precollecte_t_j"], 1) else "serieux",
            "Déchets laissés aux points faute de camions",
            f"{_fmt(tonnes)} t/jour ne peuvent pas être enlevées ({points} points touchés) : "
            f"la capacité ou le temps de travail de la flotte est dépassé.",
            tonnes_j=round(tonnes, 1), points=points))

    # ---------------------------------------------------------------- réseau
    isoles = [n for n in plan.get("non_servis", []) if n.get("raison", "").startswith("Isolé")]
    if isoles:
        constats.append(_constat(
            "POINTS_ISOLES", "critique", "Points coupés du réseau",
            f"{len(isoles)} point(s) de regroupement ne sont plus accessibles aux camions "
            "(voies fermées ou impraticables).", points=len(isoles)))
    hors = [n for n in plan.get("non_servis", []) if n.get("type") == "mailles" and "portée" in n.get("raison", "")]
    if hors:
        pop = sum(n.get("population", 0) for n in hors)
        constats.append(_constat(
            "HORS_PORTEE", "attention", "Quartiers hors de portée des charrettes",
            f"{_fmt(pop)} habitants vivent à plus de {_fmt(params.precollecte.distance_max_km, 1)} km d'un emplacement "
            "accessible : leurs déchets pré-collectés risquent de finir en dépôt sauvage.", population=pop))

    if reseau is not None and params.reseau.saison == Saison.PLUIES and plan.get("points"):
        sec = charger(surcharges={"reseau": {"saison": "seche", "troncons_fermes": params.reseau.troncons_fermes}})
        f = params.flotte
        cibles, _ = reseau.noeuds_proches([p["lon"] for p in plan["points"]], [p["lat"] for p in plan["points"]], params)
        depot, _ = reseau.noeuds_proches([f.depot.lon], [f.depot.lat], params)
        t_pluie = reseau.temps_s(depot, cibles, params)[0]
        t_sec = reseau.temps_s(depot, cibles, sec)[0]
        ok = np.isfinite(t_pluie) & np.isfinite(t_sec)
        if ok.any():
            a, b = float(np.median(t_sec[ok])) / 60, float(np.median(t_pluie[ok])) / 60
            part = float(reseau.longueur_m[reseau.revetement == NON_REVETU].sum() / reseau.longueur_m.sum())
            constats.append(_constat(
                "PLUIES_ALLONGEMENT", "serieux" if b > 1.3 * a else "attention", "Saison des pluies : trajets allongés",
                f"Temps de trajet médian garage → points : {_fmt(a)} → {_fmt(b)} min (+{_fmt(100 * (b / a - 1))} %). "
                f"{_fmt(100 * part)} % du réseau est non revêtu (pénalité ×{params.reseau.penalite_non_revetu_pluies:g}).",
                minutes_sec=round(a, 1), minutes_pluie=round(b, 1), part_non_revetue=round(part, 3)))

    # ---------------------------------------------------------------- points et capacité
    satures = [p for p in plan.get("points", []) if p.get("remplissage", 0) >= 0.95]
    capacite = [n for n in plan.get("non_servis", []) if "Capacité des points" in n.get("raison", "")]
    if satures or capacite:
        vol = sum(n.get("volume_m3_j", 0) for n in capacite)
        constats.append(_constat(
            "POINTS_SATURES", "serieux" if vol > 0 else "attention", "Points de regroupement saturés",
            f"{len(satures)} point(s) pleins à ≥ 95 % au moment du vidage ; {_fmt(vol, 1)} m³/jour de pré-collecte "
            f"sans place (nombre maximal de {params.points_regroupement.nb_max} points atteint).",
            points_satures=len(satures), volume_sans_place_m3_j=round(vol, 1)))

    # ---------------------------------------------------------------- budget, durée
    ratio = i["cout_mensuel_fcfa"] / max(i["budget_mensuel_fcfa"], 1)
    if ratio > 0.9:
        constats.append(_constat(
            "BUDGET", "critique" if ratio > 1 else "attention", "Budget",
            f"Coût mensuel {_fmt(i['cout_mensuel_fcfa'] / 1e6, 1)} M FCFA = {_fmt(100 * ratio)} % du budget.",
            ratio=round(ratio, 3)))
    durees = [t["duree_h"] for j in plan.get("jours", []) for t in j["tournees"]]
    if durees and max(durees) >= params.flotte.heures_service - 0.1 and abandons:
        constats.append(_constat(
            "TEMPS_DE_TRAVAIL", "attention", "Journées de travail saturées",
            f"Des tournées atteignent la limite de {params.flotte.heures_service:g} h : allonger les journées ou "
            "ajouter des camions augmenterait directement le tonnage enlevé.", duree_max_h=max(durees)))

    # ---------------------------------------------------------------- quartiers ajoutés
    for q in params.quartiers_ajoutes:
        ns = [n for n in plan.get("non_servis", []) if n.get("zone") == q.nom]
        servi = sum(p["population"] for p in plan.get("points", []) if p.get("zone") == q.nom)
        constats.append(_constat(
            "NOUVEAU_QUARTIER", "attention" if ns else "info", f"Nouveau quartier : {q.nom}",
            f"{_fmt(q.population)} habitants ajoutés ; {_fmt(servi)} rattachés à un point"
            + (f", {_fmt(sum(n.get('population', 0) for n in ns))} non servis." if ns else "."),
            population=q.population, population_servie=servi))

    constats.sort(key=lambda c: ORDRE[c["gravite"]])
    resume = " ; ".join(c["message"].split(" : ")[0] if len(c["message"]) > 120 else c["message"].rstrip(".")
                        for c in constats[:3]) or "Aucune tension majeure détectée dans ce plan."
    return {
        "plan_id": plan.get("id"), "scenario": plan.get("scenario"), "resume": resume, "constats": constats,
        "leviers": leviers_suggeres(constats), "methode": "deterministe",
    }


def leviers_suggeres(constats: list[dict]) -> list[dict]:
    codes = {c["code"] for c in constats}
    out = []
    if codes & {"FLOTTE_REDUITE", "COLLECTE_INCOMPLETE", "SANS_RESERVE", "TEMPS_DE_TRAVAIL"}:
        out.append({"levier": "camions_location", "titre": "Louer des camions pendant la crise",
                    "pourquoi": "rétablit la capacité perdue et sert de réserve en cas de panne"})
    if codes & {"POINTS_SATURES", "COLLECTE_INCOMPLETE"}:
        out.append({"levier": "renfort_laabal", "titre": "Redéployer la brigade Laabal sur les points saturés",
                    "pourquoi": "évite que les débordements deviennent des dépôts sauvages"})
    if codes & {"HORS_PORTEE", "NOUVEAU_QUARTIER"} or not out:
        out.append({"levier": "subvention_abonnement", "titre": "Subventionner l'abonnement à la pré-collecte",
                    "pourquoi": "réduit la part des déchets jetés par les non-abonnés"})
    if "PLUIES_ALLONGEMENT" in codes or "POINTS_ISOLES" in codes:
        out.append({"levier": "reroutage", "titre": "Reroutage préventif",
                    "pourquoi": "déjà appliqué par le recalcul : pénalité d'enlisement sur les voies non revêtues"})
    return out

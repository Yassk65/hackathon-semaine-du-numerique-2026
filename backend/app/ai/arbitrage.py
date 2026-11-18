"""8.5 — Arbitrage de crise multi-objectif (NSGA-II, pymoo).

Quand les moyens manquent, on cherche les meilleurs COMPROMIS entre trois objectifs :
    max tonnage collecté   ·   min risque sanitaire   ·   min coût
en jouant sur trois leviers :
    renfort Laabal sur les points saturés · camions loués · subvention de l'abonnement.
Chaque combinaison est évaluée sur la simulation multi-acteurs (même graine → mêmes pannes),
sur un horizon court. Le risque sanitaire pondère les dépôts sauvages par la présence de lieux
sensibles (écoles, marchés, centres de santé) dans chaque zone.

L'IA RECOMMANDE, elle ne décide pas : le front de Pareto complet est renvoyé, avec le
compromis conseillé et la situation sans levier pour comparaison.
"""

from __future__ import annotations

import json
import time
from typing import Any

import numpy as np

from app import config
from app.params.models import Parametres
from app.sim.modele import Leviers, ModeleOuaga

BORNES = {"renfort_laabal": (0.0, 0.6), "camions_location": (0, 10), "subvention_fcfa": (0.0, 1000.0)}
POIDS_COMPROMIS = {"risque": 0.4, "collecte": 0.3, "cout": 0.3}  # le risque sanitaire d'abord


def poids_zones(zones: dict) -> dict[str, float]:
    """Poids sanitaire par zone : 1 + 2 × (lieux sensibles de la zone / maximum). 1 partout si pas de données."""
    import shapely
    from shapely.geometry import shape

    fichiers = sorted(config.SNAPSHOTS_DIR.glob("lieux_*.geojson"))
    noms = [str(f["properties"].get("nom")) for f in zones["features"]]
    if not fichiers:
        return dict.fromkeys(noms, 1.0)
    lieux = json.loads(fichiers[-1].read_text(encoding="utf-8"))["features"]
    sensibles = [f for f in lieux if (f["properties"].get("amenity") in
                                      {"school", "marketplace", "hospital", "clinic", "doctors"})]
    lon = np.array([f["geometry"]["coordinates"][0] for f in sensibles])
    lat = np.array([f["geometry"]["coordinates"][1] for f in sensibles])
    compte = {nom: int(shapely.contains_xy(shape(z["geometry"]), lon, lat).sum()) if len(lon) else 0
              for nom, z in zip(noms, zones["features"], strict=True)}
    maxi = max(compte.values()) or 1
    return {nom: 1.0 + 2.0 * c / maxi for nom, c in compte.items()}


def _decoder(x) -> Leviers:
    return Leviers(renfort_laabal=round(float(x[0]), 2), camions_location=round(float(x[1])),
                   subvention_fcfa=float(round(float(x[2]) / 50) * 50))


def evaluer(params: Parametres, plan: dict, leviers: Leviers, jours: int, poids: dict[str, float]) -> dict[str, float]:
    m = ModeleOuaga(params, plan, graine=params.meta.graine, leviers=leviers)
    collecte = cout = risque = 0.0
    for _ in range(jours):
        m.step()
        collecte += m.jour.collecte_t  # tonnage enlevé par les camions (plan + location)
        cout += m.jour.cout_fcfa
        risque += sum(v * poids.get(z, 1.0) for z, v in m.sauvage.items())
    return {"collecte_t": float(collecte), "risque": float(risque / jours), "cout_fcfa": float(cout)}


def arbitrer(params: Parametres, plan: dict, zones: dict, jours: int = 20, population: int = 12,
             generations: int = 6) -> dict[str, Any]:
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.problem import ElementwiseProblem
    from pymoo.optimize import minimize

    t0 = time.perf_counter()
    poids = poids_zones(zones)
    cache: dict[Leviers, dict[str, float]] = {}

    def score(lev: Leviers) -> dict[str, float]:
        if lev not in cache:
            cache[lev] = evaluer(params, plan, lev, jours, poids)
        return cache[lev]

    class Probleme(ElementwiseProblem):
        def __init__(self) -> None:
            bas = [b[0] for b in BORNES.values()]
            haut = [b[1] for b in BORNES.values()]
            super().__init__(n_var=3, n_obj=3, xl=np.array(bas, float), xu=np.array(haut, float))

        def _evaluate(self, x, out, *args, **kwargs):
            s = score(_decoder(x))
            out["F"] = [-s["collecte_t"], s["risque"], s["cout_fcfa"]]

    res = minimize(Probleme(), NSGA2(pop_size=population), ("n_gen", generations), seed=params.meta.graine,
                   verbose=False)
    sans = score(Leviers())
    front_lev = {_decoder(x) for x in np.atleast_2d(res.X)}
    budget_horizon = params.budget.mensuel_fcfa * jours / 30

    front = []
    for lev in sorted(front_lev, key=lambda v: (v.camions_location, v.renfort_laabal, v.subvention_fcfa)):
        s = score(lev)
        front.append({
            "leviers": {"renfort_laabal": lev.renfort_laabal, "camions_location": lev.camions_location,
                        "subvention_fcfa": lev.subvention_fcfa},
            "collecte_t_j": round(s["collecte_t"] / jours, 1), "risque": round(s["risque"]),
            "cout_mensuel_fcfa": round(s["cout_fcfa"] / jours * 30), "dans_budget": s["cout_fcfa"] <= budget_horizon,
        })

    ref = {"collecte_t_j": round(sans["collecte_t"] / jours, 1), "risque": round(sans["risque"]),
           "cout_mensuel_fcfa": round(sans["cout_fcfa"] / jours * 30)}
    reco = _compromis(front, ref, params.budget.mensuel_fcfa)
    return {
        "plan_id": plan.get("id"), "horizon_jours": jours, "evaluations": len(cache),
        "duree_s": round(time.perf_counter() - t0, 2), "methode": "NSGA-II (pymoo) sur la simulation multi-acteurs",
        "objectifs": {"collecte_t_j": "maximiser", "risque": "minimiser (m³ sauvages pondérés par lieux sensibles)",
                      "cout_mensuel_fcfa": "minimiser"},
        "sans_levier": ref, "front": front, "recommande": reco,
        "explication": _expliquer(reco, ref) if reco else "Aucun compromis dans le budget : garder le plan seul.",
        "surcharges_plan": _surcharges(params, reco) if reco else None,
        "origine": "estimee",
    }


def _compromis(front: list[dict], ref: dict, budget_mensuel: float) -> dict | None:
    """Utilité = 0,4 × baisse relative du risque + 0,3 × hausse relative de la collecte
    − 0,3 × surcoût rapporté au budget mensuel. Un levier doit « payer » son coût :
    on évite ainsi le réflexe « tout louer » quand le gain marginal devient faible."""
    candidats = [f for f in front if f["dans_budget"]]
    if not candidats:
        return None

    def utilite(f: dict) -> float:
        risque = (ref["risque"] - f["risque"]) / max(ref["risque"], 1)
        collecte = (f["collecte_t_j"] - ref["collecte_t_j"]) / max(ref["collecte_t_j"], 1)
        surcout = (f["cout_mensuel_fcfa"] - ref["cout_mensuel_fcfa"]) / max(budget_mensuel, 1)
        return POIDS_COMPROMIS["risque"] * risque + POIDS_COMPROMIS["collecte"] * collecte             - POIDS_COMPROMIS["cout"] * surcout

    meilleur = max(candidats, key=utilite)
    return meilleur if utilite(meilleur) > 0 else None


def _expliquer(reco: dict, ref: dict) -> str:
    lv = reco["leviers"]
    morceaux = []
    if lv["camions_location"]:
        morceaux.append(f"louer {lv['camions_location']} camion(s)")
    if lv["renfort_laabal"]:
        morceaux.append(f"envoyer {round(100 * lv['renfort_laabal'])} % de la brigade Laabal sur les points saturés")
    if lv["subvention_fcfa"]:
        morceaux.append(f"subventionner l'abonnement de {int(lv['subvention_fcfa'])} FCFA/mois")
    action = ", ".join(morceaux) or "ne rien ajouter au plan"
    dr = (reco["risque"] - ref["risque"]) / max(ref["risque"], 1)
    dc = reco["collecte_t_j"] - ref["collecte_t_j"]
    def m(x: float) -> str:
        return f"{x / 1e6:.1f}".replace(".", ",")

    return (f"Compromis recommandé : {action}. Effet estimé sur l'horizon : {dc:+.0f} t/jour collectées, "
            f"risque sanitaire {100 * dr:+.0f} %, coût {m(reco['cout_mensuel_fcfa'])} M FCFA/mois "
            f"(contre {m(ref['cout_mensuel_fcfa'])} M sans levier).")


def _surcharges(params: Parametres, reco: dict) -> dict:
    """Ce qu'un recalcul de plan doit intégrer : les camions loués deviennent un type de la flotte."""
    lv = reco["leviers"]
    types = [t.model_dump() for t in params.flotte.types]
    if lv["camions_location"]:
        types.append({"type": "location", "nombre": lv["camions_location"], "en_panne": 0,
                      "capacite_t": params.flotte.location_capacite_t, "cout_km_fcfa": 0,
                      "cout_jour_fcfa": params.flotte.location_cout_jour_fcfa})
    return {"flotte": {"types": types}}

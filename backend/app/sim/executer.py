"""Lance N tirages de la simulation et agrège les indicateurs (moyenne, P10, P90 par jour)."""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from app.params.models import Parametres
from app.sim.modele import Leviers, ModeleOuaga

HYPOTHESES = [
    ("Ménages regroupés par point de regroupement ; ceux sans point accessible ne peuvent pas faire vider leurs "
    "déchets pré-collectés autrement qu'en dépôt sauvage."),
    ("Le taux d'abonnement tend chaque jour vers un taux désiré qui baisse avec le prix, la distance au point "
    "(au-delà de 500 m) et les débordements récents du point."),
    "Les équipes de pré-collecte d'une zone diminuent sous le seuil de rentabilité et augmentent au-delà de 1,5 fois.",
    "Un point plein déborde : l'excédent part en dépôt sauvage.",
    ("Les camions suivent les tournées du plan ; une panne dure 1 à 3 jours ; un camion de réserve reprend la "
    "tournée s'il en reste un."),
    "Une part des dépôts sauvages disparaît chaque jour hors Laabal (brûlage, récupération informelle, ruissellement).",
    "La brigade Laabal résorbe chaque jour sa capacité de dépôts sauvages, les zones les plus touchées d'abord.",
    "Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.",
]


def simuler(params: Parametres, plan: dict, jours: int | None = None, repetitions: int | None = None,
            leviers: Leviers | None = None, jour_intervention: int = 1) -> dict[str, Any]:
    t0 = time.perf_counter()
    jours = jours or params.simulation.duree_jours
    repetitions = repetitions or params.simulation.repetitions
    series: list[list[dict[str, float]]] = []
    zones_finales = []
    for k in range(repetitions):
        m = ModeleOuaga(params, plan, graine=params.meta.graine + k)
        tirage = []
        for jour in range(1, jours + 1):
            if jour == jour_intervention and leviers is not None:
                m.leviers = leviers
            m.step()
            tirage.append(m.etat())
        series.append(tirage)
        zones_finales.append(dict(m.sauvage))

    cles = list(series[0][0])
    cube = np.array([[[jour[c] for c in cles] for jour in tirage] for tirage in series])  # (rep, jour, indic)
    moyenne, p10, p90 = cube.mean(axis=0), np.percentile(cube, 10, axis=0), np.percentile(cube, 90, axis=0)
    indicateurs = {
        c: {"moyenne": _r(moyenne[:, i]), "p10": _r(p10[:, i]), "p90": _r(p90[:, i])} for i, c in enumerate(cles)
    }

    def tot(c: str) -> np.ndarray:  # total sur l'horizon, par tirage
        return cube[:, :, cles.index(c)].sum(axis=1)

    def fin(c: str) -> np.ndarray:
        return cube[:, -1, cles.index(c)]

    def resume(x: np.ndarray, chiffres: int = 1) -> dict[str, float]:
        return {"moyenne": round(float(x.mean()), chiffres), "p10": round(float(np.percentile(x, 10)), chiffres),
                "p90": round(float(np.percentile(x, 90)), chiffres)}

    collecte = tot("collecte_t")
    synthese = {
        "dechets_generes_t": resume(tot("genere_t"), 0),
        "dechets_collectes_t": resume(collecte, 0),
        "part_collectee": resume(collecte / np.maximum(tot("genere_t"), 1e-9), 3),
        "dechets_sauvages_ajoutes_t": resume(tot("sauvage_ajoute_t"), 0),
        "resorbes_laabal_t": resume(tot("laabal_t"), 0),
        "disparus_hors_laabal_t": resume(tot("resorption_informelle_t"), 0),
        "stock_sauvage_final_m3": resume(fin("stock_sauvage_m3"), 0),
        "depotoirs_actifs_final": resume(fin("depotoirs_actifs"), 0),
        "taux_abonnement_final": resume(fin("taux_abonnement"), 3),
        "equipes_precollecte_final": resume(fin("equipes_precollecte"), 0),
        "tournees_non_assurees": resume(tot("tournees_non_assurees"), 0),
        "cout_total_fcfa": resume(tot("cout_fcfa"), 0),
        "cout_par_tonne_fcfa": resume(tot("cout_fcfa") / np.maximum(collecte, 1e-9), 0),
    }
    depart = cube[:, 0, cles.index("stock_sauvage_m3")]
    synthese["evolution_stock_sauvage"] = resume((fin("stock_sauvage_m3") - depart) / np.maximum(depart, 1e-9), 3)
    return {
        "plan_id": plan.get("id"),
        "scenario_plan": plan.get("scenario"),
        "parametres": params.meta.nom,
        "jours": jours,
        "repetitions": repetitions,
        "graine": params.meta.graine,
        "duree_s": round(time.perf_counter() - t0, 2),
        "synthese": synthese,
        "stock_final_par_zone_m3": {
            z: resume(np.array([tirage.get(z, 0) for tirage in zones_finales]))
            for z in sorted(set().union(*zones_finales))
        },
        "indicateurs": indicateurs,
        "hypotheses": HYPOTHESES,
        "origine": "estimee",
    }


def _r(x: np.ndarray) -> list[float]:
    return [round(float(v), 3) for v in x]

"""Calage sur plan fixe avec un processus gaussien et amélioration espérée."""

from __future__ import annotations

import argparse
import json
from contextlib import closing
from datetime import UTC, datetime
from typing import Literal

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field
from scipy.stats import qmc
from shapely.geometry import Polygon
from shapely.ops import unary_union
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import Matern

from app import config
from app.ai.bandit import connexion_locale, sauvegarder
from app.geo.util import ProjectionLocale
from app.geo.zone import perimetre
from app.params.loader import charger
from app.plan import calcul
from app.sim.executer import simuler

OBSERVATIONS = config.PARAMS_DIR / "observations.yaml"
SORTIE = config.PARAMS_DIR / "calibrated.yaml"
NOMS = ("sensibilite_distance", "vitesse_adoption", "propension_depot_sauvage")
BORNES = np.array([[0.05, 1.20], [0.01, 0.20], [0.10, 0.70]])


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    indicateur: Literal["taux_abonnement", "depotoirs_confirmes_km2", "tonnage_ctvd_j"]
    jour: int = Field(ge=1, le=365)
    valeur: float = Field(ge=0)
    echelle: float = Field(gt=0)
    ecart_type: float = Field(default=0, ge=0)
    statut: Literal["provisoire", "mesure"]
    source: str = Field(min_length=1)


def lire_observations(chemin=OBSERVATIONS):
    lignes = yaml.safe_load(chemin.read_text(encoding="utf-8"))["observations"]
    observations = [Observation.model_validate(ligne) for ligne in lignes]
    if not observations:
        raise ValueError("Aucune observation cible")
    for o in observations:
        if o.indicateur == "taux_abonnement" and o.valeur > 1:
            raise ValueError("Le taux d'abonnement doit être compris entre 0 et 1")
    return observations


def superficie(params):
    contour, _ = perimetre(params)
    contour = unary_union([contour, *(Polygon(q.polygone) for q in params.quartiers_ajoutes)])
    centre = contour.centroid
    projection = ProjectionLocale(centre.x, centre.y)
    return contour.area * projection.kx * projection.ky / 1e6


def indicateurs(params, plan, observations, aire):
    ind = simuler(params, plan, jours=max(o.jour for o in observations), repetitions=1)["indicateurs"]
    series = {"taux_abonnement": ind["taux_abonnement"]["moyenne"],
              "depotoirs_confirmes_km2": np.array(ind["depotoirs_actifs"]["moyenne"]) / aire,
              "tonnage_ctvd_j": ind["collecte_t"]["moyenne"]}
    return np.array([series[o.indicateur][o.jour - 1] for o in observations])


def _valeurs(x):
    return BORNES[:, 0] + x * (BORNES[:, 1] - BORNES[:, 0])


def _ecart(residus):
    return np.sqrt(np.mean(np.square(residus), axis=-1))


def _candidats(rng, meilleur, nombre):
    voisins = np.clip(meilleur + rng.normal(0, 0.09, (nombre // 2, len(NOMS))), 0, 1)
    return np.vstack((rng.random((nombre // 2, len(NOMS))), voisins))


def caler(params, plan, observations, *, chemin=SORTIE, graine=42, essais=30, iterations=20):
    if not observations or essais < 2 or iterations < 0:
        raise ValueError("Il faut des observations et au moins deux essais initiaux")
    rng = np.random.default_rng(graine)
    aire = superficie(params)
    cibles = np.array([o.valeur for o in observations])
    echelles = np.array([o.echelle for o in observations])
    p = params.model_copy(update={"meta": params.meta.model_copy(update={"graine": graine})})
    reference = indicateurs(p, plan, observations, aire)

    def evaluer(x):
        valeurs = dict(zip(NOMS, map(float, _valeurs(x)), strict=True))
        variante = p.model_copy(update={"abonnement": p.abonnement.model_copy(update=valeurs)})
        return (indicateurs(variante, plan, observations, aire) - cibles) / echelles

    x = qmc.LatinHypercube(d=len(NOMS), seed=graine).random(essais)
    y = np.array([evaluer(point) for point in x])
    # Une sortie par observation, avec la même covariance spatiale dans l'hypercube normalisé.
    gp = GaussianProcessRegressor(kernel=Matern(length_scale=0.45, nu=2.5), optimizer=None,
                                  normalize_y=True, alpha=1e-5)
    for etape in range(iterations + 1):
        gp.fit(x, y)
        pertes = _ecart(y)
        i = int(np.argmin(pertes))
        if etape == iterations:
            break
        candidats = _candidats(rng, x[i], 768)
        mu, sigma = gp.predict(candidats, return_std=True)
        forme = (len(candidats), len(cibles))
        bruit = rng.standard_normal((64, 1, len(cibles)))
        pertes_tirees = _ecart(mu.reshape(forme) + sigma.reshape(forme) * bruit)
        amelioration = np.maximum(pertes[i] - pertes_tirees, 0).mean(axis=0)
        # En cas d'amélioration nulle, examiner le candidat de plus faible erreur prédite.
        indice = int(np.argmax(amelioration)) if amelioration.max() > 0 else int(np.argmin(_ecart(mu.reshape(forme))))
        suivant = candidats[indice]
        x = np.vstack((x, suivant))
        y = np.vstack((y, evaluer(suivant)))

    # Minimiseurs de fonctions tirées conjointement aux mêmes candidats (incertitude du substitut).
    candidats = np.vstack((x, _candidats(rng, x[i], 256)))
    tirages = gp.sample_y(candidats, n_samples=64, random_state=graine)
    tirages = tirages.reshape(len(candidats), len(cibles), 64).transpose(0, 2, 1)
    # Les écarts-types des cibles sont fournis dans leurs unités naturelles.
    cibles_tirees = rng.normal(cibles, [o.ecart_type for o in observations], (64, len(cibles)))
    for k, o in enumerate(observations):
        maximum = 1.0 if o.indicateur == "taux_abonnement" else np.inf
        cibles_tirees[:, k] = np.clip(cibles_tirees[:, k], 0, maximum)
    residus = tirages - (cibles_tirees - cibles) / echelles
    minimiseurs = _valeurs(candidats[np.argmin(_ecart(residus), axis=0)])
    limites = np.percentile(minimiseurs, [5, 95], axis=0)
    valeurs = dict(zip(NOMS, map(float, _valeurs(x[i])), strict=True))
    controles = rng.random((6, len(NOMS)))
    mesures = np.array([evaluer(point) for point in controles])
    prediction = gp.predict(controles).reshape(mesures.shape)
    rmse = np.sqrt(np.mean(np.square((mesures - prediction) * echelles), axis=0))
    provisoire = any(o.statut == "provisoire" for o in observations)
    avertissement = ("Calage provisoire sur cibles fictives. Validation terrain requise." if provisoire else
                     "Calage estimé sur observations renseignées. Validation métier requise.")
    resultat = {
        "avertissement": avertissement, "origine": "estimee", "statut": "provisoire" if provisoire else "estime",
        "date": datetime.now(UTC).isoformat(), "plan_id": plan.get("id"), "scenario": plan.get("scenario"),
        "graine": graine, "essais_initiaux": essais, "iterations": iterations, "surface_km2": round(aire, 3),
        "surcharges": {"abonnement": valeurs},
        "intervalles_p05_p95": {nom: limites[:, k].tolist() for k, nom in enumerate(NOMS)},
        "ecart_normalise_reference": float(_ecart((reference - cibles) / echelles)),
        "ecart_normalise_cale": float(pertes[i]),
        "validation_substitut_points_reserves": len(controles),
        "observations": [{**o.model_dump(), "reference_simulee": float(reference[k]),
                          "valeur_simulee": float(y[i, k] * echelles[k] + cibles[k]),
                          "rmse_substitut": float(rmse[k])} for k, o in enumerate(observations)],
    }
    sauvegarder(chemin, "# " + avertissement + "\n" + yaml.safe_dump(resultat, allow_unicode=True, sort_keys=False))
    return resultat


def parametres_plan(plan):
    return charger(plan.get("scenario"), plan.get("surcharges"))


def lire_plan(cx, plan_id=None):
    if plan_id is None:
        return calcul.dernier(cx)
    ligne = cx.execute("SELECT plan_json FROM plans WHERE id = ?", (plan_id,)).fetchone()
    return {**json.loads(ligne["plan_json"]), "id": plan_id} if ligne else None


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--plan-id", type=int, help="Identifiant du plan fixe (dernier plan par défaut)")
    options = cli.parse_args()
    with closing(connexion_locale()) as cx:
        plan = lire_plan(cx, options.plan_id)
    if plan is None:
        raise SystemExit("Calculer d'abord un plan sur la base de développement.")
    print(yaml.safe_dump(caler(parametres_plan(plan), plan, lire_observations()), allow_unicode=True, sort_keys=False))

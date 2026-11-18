"""Apprentissage hors ligne des coûts de tournée, comparés à événements identiques."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from app import config, db
from app.geo.reseau import NON_REVETU
from app.params.loader import charger, fusion
from app.plan import calcul
from app.sim.executer import simuler

POIDS = (1.0, 1.5, 2.0, 3.0, 4.0, 5.0)
MODELE = config.CACHE_DIR / "modeles" / "bandit.json"
SCENARIOS = ("reference", "saison_pluies", "panne_camions", "crise_jury")


def sauvegarder(chemin: Path, contenu: str):
    """Publie un fichier complet, y compris si deux tâches terminent ensemble."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = None
    try:
        with NamedTemporaryFile(dir=chemin.parent, mode="w", encoding="utf-8", delete=False) as f:
            temporaire = Path(f.name)
            f.write(contenu)
        os.replace(temporaire, chemin)
    finally:
        if temporaire is not None:
            temporaire.unlink(missing_ok=True)


def connexion_locale():
    uri = Path(db.chemin_db()).resolve().as_uri() + "?mode=ro"
    cx = sqlite3.connect(uri, uri=True)
    cx.row_factory = sqlite3.Row
    return cx


def surcharges(poids):
    return {"reseau": {"penalite_non_revetu_pluies": poids}}


def contexte(params, plan, reseau):
    """Part non revêtue pondérée par les mètres effectivement parcourus, retours inclus."""
    arcs = reseau.arc_le_plus_rapide(params)
    metres = non_revetus = 0.0
    for jour in plan["jours"]:
        for tournee in jour["tournees"]:
            geo = np.asarray(tournee["geometrie"])
            if len(geo) < 2:
                if tournee["km"] > 0:
                    raise ValueError("Géométrie de tournée manquante")
                continue
            noeuds, distances = reseau.noeuds_proches(geo[:, 0], geo[:, 1])
            if max(distances) > 0.2:
                raise ValueError("La géométrie ne correspond pas au réseau")
            indices = [arcs[a, b] for a, b in pairwise(noeuds) if a != b]
            longueurs = reseau.longueur_m[indices]
            metres += longueurs.sum()
            non_revetus += longueurs[reseau.revetement[indices] == NON_REVETU].sum()
    flotte = params.flotte.types
    remplissages = [min(p["remplissage"], 1) for p in plan["points"]]
    return np.array([1.0, float(params.reseau.saison == "pluies"), non_revetus / max(metres, 1),
                     sum(t.disponibles for t in flotte) / max(sum(t.nombre for t in flotte), 1),
                     np.mean(remplissages) if remplissages else 0.0])


def recompense(params, plan, jours):
    ind = simuler(params, plan, jours=jours, repetitions=1)["indicateurs"]

    def total(nom):
        return sum(ind[nom]["moyenne"])

    genere = max(total("genere_t"), 1e-9)
    budget = params.budget.mensuel_fcfa * jours / 30
    depassement = np.clip((total("cout_fcfa") - budget) / max(budget, 1), 0, 1)
    saturation = total("points_satures") / (jours * max(1, len(plan["points"])))
    return float(np.clip(0.5 + 0.5 * total("collecte_t") / genere - 0.2 * depassement
                         - 0.15 * saturation - 0.15 * total("sauvage_ajoute_t") / genere, 0, 1))


class LinUCB:
    """Une régression ridge par bras. La prime d'exploration reste dans l'entraînement."""

    def __init__(self, dimension=5):
        self.matrices = np.repeat(np.eye(dimension)[None], len(POIDS), axis=0)
        self.sommes = np.zeros((len(POIDS), dimension))

    def coefficients(self):
        return np.linalg.solve(self.matrices, self.sommes[..., None])[..., 0]

    def choisir(self, x):
        ecarts = np.sqrt([x @ np.linalg.solve(a, x) for a in self.matrices])
        return int(np.argmax(self.coefficients() @ x + 0.2 * ecarts))

    def observer(self, bras, x, gain):
        self.matrices[bras] += np.outer(x, x)
        self.sommes[bras] += x * gain


def _choix(modele, x):
    if x[1] == 0:  # Le multiplicateur n'a aucun effet en saison sèche.
        return None
    voisins = np.array(modele["contextes"])
    voisins = voisins[voisins[:, 1] == x[1]]
    if not len(voisins) or np.any(x < voisins.min(axis=0) - 1e-7) or np.any(x > voisins.max(axis=0) + 1e-7):
        return None
    if np.min(np.linalg.norm(voisins - x, axis=1)) > 0.2:
        return None
    gains = np.array(modele["coefficients"]) @ x
    bras = int(np.argmax(gains))
    return (POIDS[bras], float(gains[bras])) if gains[bras] > 0 else None


def recommander(params, plan, chemin=MODELE, reseau=None):
    def resultat(poids, methode, gain, raison):
        return {"bras": poids, "surcharges": surcharges(poids), "gain_estime": gain,
                "methode": methode, "origine": "estimee", "raison": raison}

    defaut = charger().reseau.penalite_non_revetu_pluies
    raison = "Modèle absent ou illisible"
    try:
        modele = json.loads(chemin.read_text(encoding="utf-8"))
        if modele["validation"]["gain_moyen"] <= 0:
            raison = "Aucun gain moyen sur les contextes réservés"
        elif (plan["demande"]["reseau"] != modele["reseau"] or params.reseau.troncons_fermes
              or params.reseau.fermer_non_revetu_pluies or params.reseau.penalite_non_revetu_pluies != defaut):
            raison = "Réseau ou fermetures hors du domaine appris"
        else:
            choix = _choix(modele, contexte(params, plan, reseau or calcul.reseau()))
            if choix:
                return resultat(choix[0], "bandit", choix[1], "Gain estimé sur la récompense normalisée")
            raison = "Contexte hors domaine ou absence de gain prévu"
    except (OSError, ValueError, TypeError, IndexError, KeyError):
        pass
    return resultat(defaut, "repli", 0.0, raison)


def experiences(graine=42):
    """Deux populations d'apprentissage encadrent une variante réservée de chaque scénario."""
    rng = np.random.default_rng(graine)
    apprentissage, validation = [], []
    for nom in SCENARIOS:
        base = charger(nom)
        for facteur, destination in [(0.88, apprentissage), (1.12, apprentissage),
                                     (rng.uniform(0.96, 1.04), validation)]:
            p = charger(nom, {"population": {"total": round(base.population.total * facteur)},
                              "meta": {"graine": graine}, "optimisation": {"duree_max_s": 0},
                              "ia": {"prediction_depots": False}})
            destination.append(p)
    return apprentissage, validation


def entrainer(contextes, validation, *, reseau=None, cx=None, jours=24, graine=42, chemin=MODELE, passages=6):
    # Les signalements peuvent arriver pendant ces calculs. Tous les bras voient le même instantané.
    with closing(sqlite3.connect(":memory:")) as instantane:
        if cx is not None:
            cx.backup(instantane)
            instantane.row_factory = sqlite3.Row
        return _entrainer(contextes, validation, reseau, instantane if cx is not None else None,
                          jours, graine, chemin, passages)


def _evaluation(p, poids, r, cx, jours, graine, extraire=False):
    modifications = {"meta": {"graine": graine}, "optimisation": {"duree_max_s": 0}, **surcharges(poids)}
    p = type(p).model_validate(fusion(p.model_dump(), modifications))
    plan = calcul.calculer(p, cx=cx, reseau_=r)
    return recompense(p, plan, jours), contexte(p, plan, r) if extraire else None


def _entrainer(contextes, validation, reseau, cx, jours, graine, chemin, passages):
    if not contextes or not validation:
        raise ValueError("Fournir des contextes d'entraînement et de validation distincts")
    empreintes = {p.model_dump_json() for p in contextes}
    if any(p.model_dump_json() in empreintes for p in validation):
        raise ValueError("Un contexte de validation figure dans l'entraînement")
    r = reseau or calcul.reseau()
    defaut = charger().reseau.penalite_non_revetu_pluies
    rng = np.random.default_rng(graine)
    politique = LinUCB()

    references = [_evaluation(p, defaut, r, cx, jours, graine, True) for p in contextes]
    cache = {}
    for _ in range(passages):
        for i in rng.permutation(len(contextes)):
            p, (reference, x) = contextes[i], references[i]
            bras = politique.choisir(x)
            cle = (i, bras)
            if cle not in cache:
                score = reference
                if p.reseau.saison == "pluies" and POIDS[bras] != defaut:
                    score, _ = _evaluation(p, POIDS[bras], r, cx, jours, graine)
                cache[cle] = score - reference
            politique.observer(bras, x, cache[cle])
    modele = {"reseau": r.source, "poids": list(POIDS), "graine": graine, "jours": jours,
              "coefficients": politique.coefficients().tolist(), "contextes": [x.tolist() for _, x in references]}
    modele["validation"] = valider(modele, validation, r, cx)
    sauvegarder(chemin, json.dumps(modele, ensure_ascii=False, allow_nan=False, indent=2))
    return modele["validation"]


def valider(modele, contextes, reseau, cx):
    """Évalue la politique figée sur des contextes réservés, sans mettre à jour ses coefficients."""
    mesures = []
    defaut = charger().reseau.penalite_non_revetu_pluies
    conditions = (reseau, cx, modele["jours"], modele["graine"])
    for p in contextes:
        reference, x = _evaluation(p, defaut, *conditions, extraire=True)
        choix = _choix(modele, x)
        poids = choix[0] if choix else defaut
        score = reference if poids == defaut else _evaluation(p, poids, *conditions)[0]
        mesures.append({"scenario": p.meta.nom, "population": p.population.total, "poids": poids,
                        "reference": reference, "politique": score, "gain": score - reference})
    gains = [m["gain"] for m in mesures]
    return {"mesures": mesures, "reference_moyenne": float(np.mean([m["reference"] for m in mesures])),
            "politique_moyenne": float(np.mean([m["politique"] for m in mesures])),
            "gain_moyen": float(np.mean(gains)), "ecart_type_gains": float(np.std(gains))}


if __name__ == "__main__":
    with closing(connexion_locale()) as connexion:
        print(json.dumps(entrainer(*experiences(), cx=connexion), ensure_ascii=False, indent=2))

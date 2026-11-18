"""Lance N tirages de la simulation, agrège les indicateurs (moyenne, P10, P90 par jour) et les KPI.

KPI de la spécification (4.3) : taux de résorption des dépotoirs (nombre et volume), coûts d'exploitation
(cumulés, par tonne, par km, par habitant, par poste), temps moyen d'intervention (validation → évacuation),
utilisation du budget (part consommée, rythme de dépense, projection en fin de mois).
"""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from app.params.models import Parametres
from app.sim.depotoirs import EN_EVACUATION, NOMS_STATUTS, RESORBE, VERIFIE
from app.sim.modele import POSTES, Leviers, ModeleOuaga

HYPOTHESES = [
    ("Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur "
     "socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives."),
    ("L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée "
     "(débordements, retards de pré-collecte) et taux d'abonnement du voisinage."),
    ("Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une "
     "part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, "
     "près d'un dépotoir laissé au-delà du délai critique)."),
    ("Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte "
     "de capacité ; plus de place → une part déversée, le reste attend le lendemain."),
    ("Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, "
     "validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent "
     "jamais de camion : la vérification passe avant."),
    ("Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, "
     "puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs "
     "validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap)."),
    ("Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, "
     "dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan "
     "complet (OR-Tools) se recalcule depuis le tableau de bord."),
    ("Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences "
     "reçoivent des passages en plus."),
    ("Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond "
     "inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux."),
    "Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.",
]


def avec_evenements(params: Parametres, evenements: list | None) -> Parametres:
    """Ajoute des événements datés aux paramètres (sans toucher au fichier de scénario)."""
    if not evenements:
        return params
    sim = params.simulation.model_copy(update={"evenements": [*params.simulation.evenements, *evenements]})
    return params.model_copy(update={"simulation": sim})


def executer(params: Parametres, plan: dict, jours: int, graine: int, leviers: Leviers | None = None,
             jour_intervention: int = 1, journaliser: bool = False) -> tuple[ModeleOuaga, list[dict[str, float]]]:
    m = ModeleOuaga(params, plan, graine=graine, journaliser=journaliser)
    serie = []
    for jour in range(1, jours + 1):
        if jour == jour_intervention and leviers is not None:
            m.leviers = leviers
            if journaliser and leviers != Leviers():
                m.noter("intervention", "Décision de la mairie appliquée : " + _leviers_texte(leviers))
        m.step()
        serie.append(m.etat())
    return m, serie


def simuler(params: Parametres, plan: dict, jours: int | None = None, repetitions: int | None = None,
            leviers: Leviers | None = None, jour_intervention: int = 1) -> dict[str, Any]:
    t0 = time.perf_counter()
    jours = jours or params.simulation.duree_jours
    repetitions = repetitions or params.simulation.repetitions
    series: list[list[dict[str, float]]] = []
    modeles: list[ModeleOuaga] = []
    for k in range(repetitions):
        m, serie = executer(params, plan, jours, params.meta.graine + k, leviers, jour_intervention, journaliser=k == 0)
        series.append(serie)
        modeles.append(m)

    cles = list(series[0][0])
    cube = np.array([[[jour[c] for c in cles] for jour in tirage] for tirage in series])  # (rep, jour, indic)
    moyenne, p10, p90 = cube.mean(axis=0), np.percentile(cube, 10, axis=0), np.percentile(cube, 90, axis=0)
    indicateurs = {c: {"moyenne": _r(moyenne[:, i]), "p10": _r(p10[:, i]), "p90": _r(p90[:, i])}
                   for i, c in enumerate(cles)}

    def tot(c: str) -> np.ndarray:  # total sur l'horizon, par tirage
        return cube[:, :, cles.index(c)].sum(axis=1)

    def fin(c: str) -> np.ndarray:
        return cube[:, -1, cles.index(c)]

    collecte = tot("collecte_t")
    cout = tot("cout_fcfa")
    pop = float(modeles[0].g["population"].sum()) or 1.0
    enveloppe = params.budget.mensuel_fcfa * jours / 30
    rythme = cube[:, -min(7, jours):, cles.index("cout_fcfa")].mean(axis=1)  # FCFA/jour, 7 derniers jours
    kpi = [_kpi(m) for m in modeles]

    def k(nom: str) -> np.ndarray:
        return np.array([x[nom] for x in kpi], dtype=float)

    synthese = {
        "dechets_generes_t": _resume(tot("genere_t"), 0),
        "dechets_collectes_t": _resume(collecte, 0),
        # Collecte régulière (vidage des points) rapportée à la production ; l'enlèvement des dépotoirs est à part.
        "part_collectee": _resume((collecte - tot("collecte_depotoirs_t")) / np.maximum(tot("genere_t"), 1e-9), 3),
        "dechets_sauvages_ajoutes_t": _resume(tot("sauvage_ajoute_t"), 0),
        "resorbes_laabal_t": _resume(tot("laabal_t"), 0),
        "enleves_depotoirs_camions_t": _resume(tot("collecte_depotoirs_t"), 0),
        "disparus_hors_laabal_t": _resume(tot("resorption_informelle_t"), 0),
        "entraines_caniveaux_t": _resume(tot("caniveaux_t"), 0),
        "stock_sauvage_final_m3": _resume(fin("stock_sauvage_m3"), 0),
        "depotoirs_actifs_final": _resume(fin("depotoirs_actifs"), 0),
        "taux_abonnement_final": _resume(fin("taux_abonnement"), 3),
        "equipes_precollecte_final": _resume(fin("equipes_precollecte"), 0),
        "tournees_non_assurees": _resume(tot("tournees_non_assurees"), 0),
        "collectes_reportees": _resume(tot("collectes_reportees"), 0),
        "reoptimisations": _resume(tot("reoptimisations"), 0),
        # Signalements et vérification
        "signalements_recus": _resume(tot("signalements"), 0),
        "pieges_detectes": _resume(tot("pieges_detectes"), 0),
        "fausses_alertes_ecartees": _resume(tot("fausses_alertes_ecartees"), 0),
        "doublons_filtres": _resume(tot("doublons_filtres"), 0),
        "deplacements_evites": _resume(tot("deplacements_evites"), 0),
        # KPI 4.3
        "taux_resorption_nombre": _resume(k("taux_resorption_nombre"), 3),
        "taux_resorption_volume": _resume(k("taux_resorption_volume"), 3),
        "temps_moyen_intervention_j": _resume(k("temps_moyen_intervention_j"), 1),
        "delai_signalement_evacuation_j": _resume(k("delai_signalement_evacuation_j"), 1),
        "cout_total_fcfa": _resume(cout, 0),
        "cout_par_tonne_fcfa": _resume(cout / np.maximum(collecte, 1e-9), 0),
        "cout_par_km_fcfa": _resume(cout / np.maximum(tot("km"), 1e-9), 0),
        "cout_par_habitant_mois_fcfa": _resume(cout / pop * 30 / jours, 1),
        "part_budget_consommee": _resume(cout / max(enveloppe, 1e-9), 3),
        "rythme_depense_fcfa_jour": _resume(rythme, 0),
        "projection_mensuelle_fcfa": _resume(rythme * 30, 0),
        "ecart_budget_mensuel_fcfa": _resume(params.budget.mensuel_fcfa - rythme * 30, 0),
        "jours_mode_economie": _resume(tot("mode_economie"), 0),
    }
    depart = cube[:, 0, cles.index("stock_sauvage_m3")]
    synthese["evolution_stock_sauvage"] = _resume((fin("stock_sauvage_m3") - depart) / np.maximum(depart, 1e-9), 3)
    couts_par_poste = {poste: _resume(tot(f"cout_{poste}_fcfa"), 0) for poste in POSTES}
    zones = [m.sauvage for m in modeles]
    premier = modeles[0]
    return {
        "plan_id": plan.get("id"),
        "scenario_plan": plan.get("scenario"),
        "parametres": params.meta.nom,
        "jours": jours,
        "repetitions": repetitions,
        "graine": params.meta.graine,
        "duree_s": round(time.perf_counter() - t0, 2),
        "synthese": synthese,
        "couts_par_poste": couts_par_poste,
        "budget": {"mensuel_fcfa": params.budget.mensuel_fcfa, "enveloppe_horizon_fcfa": round(enveloppe),
                   "seuil_alerte": params.simulation.mairie.seuil_alerte_budget},
        "stock_final_par_zone_m3": {z: _resume(np.array([t.get(z, 0) for t in zones]))
                                    for z in sorted(set().union(*zones))},
        "indicateurs": indicateurs,
        "journal": premier.journal[:200],
        "evenements": [e.model_dump() for e in params.simulation.evenements],
        "nouveaux_quartiers": premier.quartiers,
        "lieux_sensibles": premier.sensibilite.source,
        "hypotheses": HYPOTHESES,
        "origine": "estimee",
    }


def _kpi(m: ModeleOuaga, zone: int | None = None) -> dict[str, float]:
    """KPI de résorption et de délais, sur les dépotoirs validés (au départ ou pendant la période)."""
    d = m.depotoirs
    statut, verifie, signale, evacue = d.vue("statut"), d.vue("verifie"), d.vue("signale"), d.vue("evacue")
    valides = verifie >= 0
    if zone is not None:
        valides &= d.vue("zone") == zone
    resorbes = valides & (statut == RESORBE)
    enleve = d.vue("volume_enleve")[valides].sum()
    restant = d.vue("volume")[valides & ((statut == VERIFIE) | (statut == EN_EVACUATION))].sum()
    sig = resorbes & (signale >= 0)
    return {
        "taux_resorption_nombre": resorbes.sum() / max(valides.sum(), 1),
        "taux_resorption_volume": enleve / max(enleve + restant, 1e-9),
        "temps_moyen_intervention_j": float((evacue[resorbes] - verifie[resorbes]).mean()) if resorbes.any() else 0.0,
        "delai_signalement_evacuation_j": float((evacue[sig] - signale[sig]).mean()) if sig.any() else 0.0,
    }


def _leviers_texte(l: Leviers) -> str:
    morceaux = []
    if l.camions_location:
        morceaux.append(f"{l.camions_location} camion(s) loué(s)")
    if l.renfort_laabal:
        morceaux.append(f"{round(l.renfort_laabal * 100)} % de la brigade en renfort aux points")
    if l.subvention_fcfa:
        morceaux.append(f"aide de {round(l.subvention_fcfa)} FCFA/mois sur l'abonnement")
    return ", ".join(morceaux) or "aucune"


def _resume(x: np.ndarray, chiffres: int = 1) -> dict[str, float]:
    return {"moyenne": round(float(x.mean()), chiffres), "p10": round(float(np.percentile(x, 10)), chiffres),
            "p90": round(float(np.percentile(x, 90)), chiffres)}


def _r(x: np.ndarray) -> list[float]:
    return [round(float(v), 3) for v in x]


# ---------------------------------------------------------------------------------------------- export GeoJSON

MAX_DEPOTOIRS = 6000


def etat_geojson(m: ModeleOuaga, secteurs: dict | None = None, scenario: str | None = None) -> dict[str, Any]:
    """État de la simulation au jour courant, en GeoJSON ouvert (couches distinguées par `couche`).

    Couches : points_regroupement (remplissage, statut), depotoirs (cycle de vie), tournees (lignes par
    camion pour le jour du cycle), secteurs (y compris nouveaux quartiers, avec indicateurs), zones_intemperies.
    Coordonnées WGS 84 (EPSG:4326) superposables à OpenStreetMap et Open Buildings.
    """
    jour = m.jour_courant
    commun = {"origine": "simulation", "jour": jour, "scenario": scenario}
    features: list[dict] = []
    seuil = m.params.simulation.points.seuil_alerte
    for p in m.points.values():
        r = p.remplissage
        statut = ("hors_service" if m.p_hs[p.k] else "inaccessible" if (m.p_inondable[p.k] and m.p_pluie[p.k])
                  else "sature" if r >= 0.95 else "alerte" if r >= seuil else "normal")
        features.append(_point(p.lon, p.lat, {**commun, "couche": "points_regroupement", "id": p.id_, "zone": p.zone,
                                              "remplissage": round(r, 3), "stock_m3": round(p.stock, 2),
                                              "capacite_m3": round(p.capacite, 1), "statut": statut,
                                              "inondable": bool(m.p_inondable[p.k]), "dans_plan": p.dans_plan}))

    d = m.depotoirs
    statut = d.vue("statut")
    actifs = np.flatnonzero(statut < RESORBE)
    traites = np.flatnonzero(statut == RESORBE)
    traites = traites[np.argsort(-d.vue("evacue")[traites])]
    choisis = np.concatenate([actifs[np.argsort(-d.vue("volume")[actifs])], traites])[:MAX_DEPOTOIRS]
    for i in choisis:
        props = {**commun, "couche": "depotoirs", "id": f"D{i:05d}", "statut": NOMS_STATUTS[statut[i]],
                 "zone": m.zones[d.zone[i]], "volume_m3": round(float(d.volume[i]), 2),
                 "volume_enleve_m3": round(float(d.volume_enleve[i]), 2), "sensible": bool(d.sensible[i]),
                 "camion_requis": bool(d.camion[i])}
        for cle in ("cree", "signale", "verifie", "evacue"):
            v = int(getattr(d, cle)[i])
            props[f"{cle}_jour"] = v if v >= 0 else None
        if d.volume_estime[i] > 0:
            props["volume_estime_m3"] = round(float(d.volume_estime[i]), 2)
        features.append(_point(float(d.lon[i]), float(d.lat[i]), props))

    jour_cycle = (jour - 1) % m.n_jours if jour else 0
    for j in m.plan.get("jours", []):
        if j["jour"] != jour_cycle:
            continue
        for t in j["tournees"]:
            if len(t.get("geometrie") or []) < 2:
                continue
            executant = m.jour.affectations.get(t["camion"])
            etat = "planifiee" if not jour else "non_assuree" if executant is None else (
                "assuree" if executant == t["camion"] else "reaffectee")
            features.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": t["geometrie"]},
                             "properties": {**commun, "couche": "tournees", "camion": t["camion"], "type": t["type"],
                                            "jour_cycle": jour_cycle, "km": t["km"],
                                            "camion_executant": executant, "etat": etat}})

    volumes = m.depotoirs.volume_par_zone(len(m.zones))
    actifs_zone = np.bincount(d.vue("zone")[statut < RESORBE], minlength=len(m.zones))
    g = m.g
    pop = np.bincount(g["zone"], weights=g["population"], minlength=len(m.zones))
    abon = np.bincount(g["zone"], weights=g["population"] * g["abonnement"], minlength=len(m.zones))

    def stats(nom: str) -> dict:
        k = m.zones.index(nom) if nom in m.zones else None
        if k is None:
            return {}
        return {**_kpi(m, zone=k), "population": round(float(pop[k])), "stock_sauvage_m3": round(float(volumes[k]), 1),
                "depotoirs_actifs": int(actifs_zone[k]), "taux_abonnement": round(float(abon[k] / max(pop[k], 1)), 3)}

    for f in (secteurs or {}).get("features", []):
        nom = str(f["properties"].get("nom"))
        features.append({"type": "Feature", "geometry": f["geometry"],
                         "properties": {**commun, "couche": "secteurs", "nom": nom, "nouveau": False, **stats(nom)}})
    for q in m.quartiers:
        anneau = [list(x) for x in q["polygone"]]
        if anneau[0] != anneau[-1]:
            anneau.append(anneau[0])
        features.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [anneau]},
                         "properties": {**commun, "couche": "secteurs", "nom": q["nom"], "nouveau": True,
                                        "apparu_jour": q["jour"], "point_propose": q["point"],
                                        "ouverture_point_jour": q["ouverture"], **stats(q["nom"])}})
    if m.pluie:
        for p in m.points.values():
            if m.p_inondable[p.k] and m.p_pluie[p.k]:
                features.append({"type": "Feature", "geometry": _cercle(p.lon, p.lat, 250),
                                 "properties": {**commun, "couche": "zones_intemperies", "point": p.id_,
                                                "effet": "point inaccessible aux camions (bas-fond ou piste)"}})
    return {"type": "FeatureCollection", "features": features,
            "metadata": {"jour": jour, "scenario": scenario, "origine": "estimee", "crs": "EPSG:4326",
                         "couches": ["points_regroupement", "depotoirs", "tournees", "secteurs", "zones_intemperies"],
                         "statuts_depotoirs": list(NOMS_STATUTS), "lieux_sensibles": m.sensibilite.source,
                         "licence": "ODbL (fond OpenStreetMap) ; données simulées, estimées"}}


def _point(lon: float, lat: float, props: dict) -> dict:
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            "properties": props}


def _cercle(lon: float, lat: float, rayon_m: float, n: int = 16) -> dict:
    kx = 111_320.0 * math.cos(math.radians(lat))
    anneau = [[round(lon + rayon_m * math.cos(a) / kx, 6), round(lat + rayon_m * math.sin(a) / 111_320.0, 6)]
              for a in np.linspace(0, 2 * math.pi, n + 1)]
    return {"type": "Polygon", "coordinates": [anneau]}

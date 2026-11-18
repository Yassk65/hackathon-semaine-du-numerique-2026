"""Répétitions déterministes, agrégats (moyenne, P10, P90) et export GeoJSON du simulateur Mesa."""

from __future__ import annotations

import sqlite3
import time

import numpy as np

from app.simulation_mesa.donnees import zone_depuis_plan
from app.simulation_mesa.modele import ModeleOuagaMesa, Zone
from app.simulation_mesa.schemas import (DemandeSimulation, Intervalle, NonServi, ParametresSimulation,
                                         ResultatSimulation, SerieJournaliere)

UNITES = {
    "produits_t": "t/jour", "precollectes_t": "t/jour", "collectes_t": "t/jour", "resorbes_t": "t/jour",
    "sauvages_ajoutes_t": "t/jour", "stock_sauvage_t": "t", "depotoirs_actifs": "dépotoirs",
    "taux_abonnement_pct": "%", "couverture_pct": "%", "points_satures": "points", "camions_disponibles": "camions",
    "tournees_non_assurees": "tournées/jour", "km": "km/jour", "depenses_cumulees_fcfa": "FCFA",
    "cout_par_tonne_fcfa": "FCFA/t", "budget_utilise_pct": "%",
}
CUMULES = ("produits_t", "precollectes_t", "collectes_t", "resorbes_t", "sauvages_ajoutes_t", "km",
           "tournees_non_assurees")
FINAUX = ("stock_sauvage_t", "depotoirs_actifs", "taux_abonnement_pct", "depenses_cumulees_fcfa",
          "cout_par_tonne_fcfa", "budget_utilise_pct")
MOYENS = ("couverture_pct", "points_satures", "camions_disponibles")


def _intervalle(valeurs) -> Intervalle:
    v = np.asarray(valeurs, dtype=float)
    return Intervalle(moyenne=round(float(v.mean()), 3), p10=round(float(np.percentile(v, 10)), 3),
                      p90=round(float(np.percentile(v, 90)), 3))


def repeter(p: ParametresSimulation, zone: Zone, evenements, n: int | None = None, graine: int | None = None
            ) -> list[ModeleOuagaMesa]:
    """N répétitions aux graines graine, graine+1, … : mêmes graines ⇒ mêmes résultats."""
    n = n or p.repetitions
    graine = p.graine if graine is None else graine
    modeles = []
    for k in range(n):
        m = ModeleOuagaMesa(p, zone, list(evenements), graine + k)
        m.lancer()
        modeles.append(m)
    return modeles


def agreger(modeles: list[ModeleOuagaMesa]) -> tuple[dict[str, Intervalle], list[SerieJournaliere], list[NonServi]]:
    series = []
    for nom, unite in UNITES.items():
        mat = np.array([m.series[nom] for m in modeles], dtype=float)
        series.append(SerieJournaliere(nom=nom, unite=unite,
                                       moyenne=[round(x, 3) for x in mat.mean(axis=0)],
                                       p10=[round(x, 3) for x in np.percentile(mat, 10, axis=0)],
                                       p90=[round(x, 3) for x in np.percentile(mat, 90, axis=0)]))
    kpis = {f"{nom}_total": _intervalle([sum(m.series[nom]) for m in modeles]) for nom in CUMULES}
    kpis |= {f"{nom}_final": _intervalle([m.series[nom][-1] for m in modeles]) for nom in FINAUX}
    kpis |= {f"{nom}_moyen": _intervalle([np.mean(m.series[nom]) for m in modeles]) for nom in MOYENS}
    kpis["ecart_bilan_matiere_m3"] = _intervalle([m.ecart_bilan_max for m in modeles])
    motifs = sorted({k for m in modeles for k in m.non_servis_cumul})
    non_servis = [NonServi(motif=k, volume_m3=round(float(np.mean([m.non_servis_cumul.get(k, 0) for m in modeles])), 1),
                           jours=round(float(np.mean([m.non_servis_jours.get(k, 0) for m in modeles]))))
                  for k in motifs]
    non_servis.sort(key=lambda x: -x.volume_m3)
    return kpis, series, non_servis


def geojson(modele: ModeleOuagaMesa, zone: Zone) -> dict:
    """État final de la première répétition : points (remplissage, saturation, accessibilité), quartiers,
    tournées du plan, zones touchées par les pluies. Chaque objet porte son `origine`."""
    feats = []
    for pt in modele.points():
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [pt.lon, pt.lat]},
                      "properties": {"couche": "points_regroupement", "nom": pt.nom, "origine": pt.origine,
                                     "remplissage": round(min(pt.remplissage, 1.0), 3), "sature": pt.sature,
                                     "accessible": pt.accessible, "stock_m3": round(pt.stock_m3, 2)}})
        if not pt.accessible:
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [pt.lon, pt.lat]},
                          "properties": {"couche": "zones_affectees", "motif": "Point inaccessible (pluies)",
                                         "origine": "estimee"}})
    for g in modele.groupes():
        lon, lat = (g.point.lon, g.point.lat) if g.point else (None, None)
        if lon is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                      "properties": {"couche": "quartiers", "nom": g.nom, "origine": g.origine,
                                     "population": round(g.population), "taux_abonnement": round(g.taux_abonnement, 3),
                                     "qualite_service": round(g.qualite_service, 3)}})
    for t in zone.tournees or []:
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": t["geometrie"]},
                      "properties": {"couche": "tournees", "camion": t["camion"], "jour": t["jour"], "origine": "estimee"}})
    return {"type": "FeatureCollection", "metadata": {
        "crs": "EPSG:4326", "origine_donnees_entree": zone.origine, "source": zone.source,
        "avertissement": "Résultats simulés (estimés). Données d'entrée " + (
            "FICTIVES de démonstration." if zone.origine == "synthetique" else "estimées par le planificateur.")},
        "features": feats}


def simuler(demande: DemandeSimulation, cx: sqlite3.Connection | None = None, zone: Zone | None = None
            ) -> ResultatSimulation:
    t0 = time.perf_counter()
    p = demande.parametres
    zone = zone or zone_depuis_plan(cx, p.arrondissement)
    modeles = repeter(p, zone, demande.evenements)
    kpis, series, non_servis = agreger(modeles)
    return ResultatSimulation(
        arrondissement=zone.nom, duree_jours=p.duree_jours, repetitions=p.repetitions, graine=p.graine,
        duree_calcul_s=round(time.perf_counter() - t0, 2), origine_donnees_entree=zone.origine,  # type: ignore[arg-type]
        source_donnees=zone.source, kpis=kpis, series=series, non_servis=non_servis,
        journal=modeles[0].journal[:200],
        hypotheses=[
            "Ménages agrégés par point de regroupement ; production = population × kg/hab/j × facteur pluies.",
            "Abonnement révisé chaque semaine selon tarif, distance au point et qualité du service observée.",
            "Non-abonnés : apport au point s'il est à moins de 400 m et non saturé, sinon dépôt sauvage "
            "(propension majorée par la distance et les dépotoirs existants) ou brûlage/enfouissement.",
            "Camions : capacité × voyages vers le CTVD, pannes aléatoires (1 à 4 j) ou imposées ; pluies : transport "
            "et pré-collecte ralentis, part des points inaccessibles.",
            "Mairie : vidage des points dus (fréquence) ou saturés, mode économie au-delà du rythme budgétaire, "
            "location si activée.",
            f"Données d'entrée : {zone.source} — paramètres provisoires, à confirmer avec la mairie.",
        ],
        parametres=p, evenements=demande.evenements, geojson=geojson(modeles[0], zone),
    )

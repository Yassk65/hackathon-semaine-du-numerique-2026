"""Calcul d'un plan de gestion complet + contrôles de cohérence.

demande → candidats → placement des points → calendrier de vidage → tournées par jour
→ géométries → besoins non servis (avec raison) → indicateurs → contrôles.

Le plan reste EXÉCUTABLE même quand les moyens manquent : ce qui ne peut pas être servi
est listé avec une raison concrète, jamais ignoré.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import numpy as np

from app.geo import reseau as rs
from app.geo.zone import arrondissements, perimetre
from app.params.models import Parametres
from app.plan import candidats as cd
from app.plan import demande as dm
from app.plan import placement as pm
from app.plan import tournees as tr

_RESEAU: rs.Reseau | None = None
_VERROU = threading.Lock()
PART_PLACEMENT = 0.3  # part du budget de temps pour le placement (le reste pour les tournées)


def reseau() -> rs.Reseau:
    global _RESEAU
    with _VERROU:
        if _RESEAU is None:
            _RESEAU = rs.charger()
        return _RESEAU


def _depotoirs_confirmes(cx: sqlite3.Connection | None, params: Parametres) -> list[tr.Visite]:
    if cx is None:
        return []
    lignes = cx.execute("SELECT id, lon, lat, volume_m3 FROM signalements WHERE statut = 'confirme'").fetchall()
    return [tr.Visite(f"D-{r['id'][:8]}", "depotoir", r["lon"], r["lat"],
                      r["volume_m3"] * params.dechets.densite_kg_m3 / 1000) for r in lignes]


def _calendrier(charges: np.ndarray, n_jours: int) -> np.ndarray:
    """Répartit les points sur les jours du cycle (plus lourd d'abord vers le jour le moins chargé)."""
    jour = np.zeros(len(charges), dtype=int)
    total = np.zeros(n_jours)
    for i in np.argsort(-charges):
        j = int(np.argmin(total))
        jour[i] = j
        total[j] += charges[i]
    return jour


def calculer(
    params: Parametres,
    scenario: str | None = None,
    cx: sqlite3.Connection | None = None,
    precedent: dict | None = None,
    reseau_: rs.Reseau | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    r = reseau_ or reseau()
    budget = params.optimisation.duree_max_s
    chrono: dict[str, float] = {}

    def top(nom: str, debut: float) -> float:
        chrono[nom] = round(time.perf_counter() - debut, 2)
        return time.perf_counter()

    t = time.perf_counter()
    per, origine_perimetre = perimetre(params)
    zones = arrondissements(params)
    dem = dm.estimer(params, r, per, zones)
    t = top("demande", t)

    # IA 8.1 : demande anticipée (dépôts sauvages prédits). Utilisée UNIQUEMENT si un modèle LightGBM
    # validé existe : le repli « densité » ne ferait que recompter la population déjà dans la demande.
    info_prediction: dict = {"utilisee": False}
    if params.ia.active and params.ia.prediction_depots and cx is not None:
        try:
            from app.ai.prediction import predire

            pred = predire(params, dem, cx, reseau=r, plan=precedent)
            info_prediction = {"methode": pred["methode"], "donnees_entrainement": pred["donnees_entrainement"],
                               "avertissement": pred.get("avertissement", ""), "utilisee": False}
            if pred["methode"] == "lightgbm":
                anticipe = np.asarray(pred["volume_m3_j"], dtype=float) * params.abonnement.taux_initial
                dem.volume_precollecte_m3_j = dem.volume_precollecte_m3_j + anticipe
                info_prediction.update(utilisee=True, volume_anticipe_m3_j=round(float(anticipe.sum()), 1))
        except Exception as e:  # noqa: BLE001 — l'IA ne doit jamais empêcher le calcul du plan
            info_prediction = {"utilisee": False, "erreur": str(e)[:200]}
    t = top("ia_prediction", t)

    prec_points = [(p["lon"], p["lat"]) for p in (precedent or {}).get("points", [])]
    supplementaires: list[tuple[float, float]] = []
    if params.ia.active and params.ia.candidats_clustering:
        try:  # IA 8.2 : candidats supplémentaires au cœur des foyers de demande ; repli = grille seule
            from app.ai.candidats import proposer

            # Ciblé là où la grille régulière peut tomber à côté de l'habitat : les quartiers ajoutés.
            cibles = {q.nom for q in params.quartiers_ajoutes}
            if cibles:
                supplementaires = proposer(params, dem, zones_cibles=cibles)
        except Exception as e:  # noqa: BLE001
            chrono["ia_candidats_erreur"] = str(e)[:200]
    t = top("ia_candidats", t)
    cands, isoles = cd.generer(params, r, per, precedents=prec_points, supplementaires=supplementaires)
    t = top("candidats", t)

    pl = pm.placer(params, dem, cands, duree_max_s=budget * PART_PLACEMENT, reseau=r)
    t = top("placement", t)

    # ---------------------------------------------------------------- points ouverts et calendrier
    f = params.frequences.vidage_points_jours
    n_jours = max(1, round(f))
    servi = pl.affectation >= 0
    vol_point = np.bincount(pl.affectation[servi], weights=dem.volume_precollecte_m3_j[servi], minlength=cands.n)
    pop_point = np.bincount(pl.affectation[servi], weights=dem.population[servi], minlength=cands.n)
    dist_point = np.bincount(pl.affectation[servi], weights=dem.population[servi] * pl.distance_m[servi],
                             minlength=cands.n) / np.maximum(pop_point, 1e-9)
    ouverts = pl.ouverts
    charges_t = vol_point[ouverts] * f * params.dechets.densite_kg_m3 / 1000
    jour_point = _calendrier(charges_t, n_jours)
    prec_set = {(round(lo, 5), round(la, 5)) for lo, la in prec_points}

    points = []
    for k, j in enumerate(ouverts):
        lon, lat = float(cands.lon[j]), float(cands.lat[j])
        points.append({
            "id": cands.nom[j], "lon": lon, "lat": lat, "jour": int(jour_point[k]),
            "volume_m3_j": round(float(vol_point[j]), 2), "population": int(pop_point[j]),
            "distance_moy_m": round(float(dist_point[j])),
            "remplissage": round(float(vol_point[j] * f / params.points_regroupement.capacite_m3), 3),
            "charge_t": round(float(charges_t[k]), 2), "existant": bool(cands.existant[j]),
            "nouveau": bool(prec_points) and (round(lon, 5), round(lat, 5)) not in prec_set,
            "zone": str(dem.zone[np.flatnonzero(pl.affectation == j)[0]]) if (pl.affectation == j).any() else "?",
            "origine": "estimee",
        })

    # ---------------------------------------------------------------- tournées
    depotoirs = _depotoirs_confirmes(cx, params)
    visites_jour: list[list[tr.Visite]] = [[] for _ in range(n_jours)]
    for p in points:
        visites_jour[p["jour"]].append(tr.Visite(p["id"], "point", p["lon"], p["lat"], p["charge_t"]))
    visites_jour[0] += depotoirs  # sites confirmés : enlevés dès le premier jour du cycle

    duree_jour = budget * (1 - PART_PLACEMENT) / n_jours if budget > 0 else 0.0
    with ThreadPoolExecutor(max_workers=n_jours if params.optimisation.paralleliser else 1) as ex:
        jours = list(ex.map(lambda a: tr.planifier_jour(a[0], a[1], params, r, duree_jour), enumerate(visites_jour)))
    t = top("tournees", t)
    tr.completer_geometrie(jours, r, params)
    t = top("geometrie", t)

    # ---------------------------------------------------------------- non servis (avec raison)
    non_servis: list[dict] = list(isoles)
    portee = params.precollecte.distance_max_km
    hors = ~servi
    if hors.any():
        from scipy.spatial import cKDTree

        from app.geo.util import ProjectionLocale

        proj = ProjectionLocale(float(np.mean(dem.lon)), float(np.mean(dem.lat)))
        cxy = np.column_stack(proj.xy(cands.lon, cands.lat))
        mxy = np.column_stack(proj.xy(dem.lon[hors], dem.lat[hors]))
        d, _ = cKDTree(cxy).query(mxy)
        loin = d * params.optimisation.facteur_detour_precollecte > portee * 1000
        for zone in sorted({str(z) for z in dem.zone[hors]}):
            dans = dem.zone[hors] == zone
            for est_loin, raison in ((True, (f"Hors de portée des charrettes (aucun emplacement accessible à moins de "
                                             f"{portee:g} km)")),
                                     (False, ("Capacité des points de regroupement insuffisante dans la zone "
                                             "(nombre maximal de points atteint)"))):
                sel = dans & (loin == est_loin)
                if sel.any():
                    idx = np.flatnonzero(hors)[sel]
                    non_servis.append({
                        "type": "mailles", "zone": zone, "mailles": int(sel.sum()),
                        "population": int(dem.population[idx].sum()),
                        "volume_m3_j": round(float(dem.volume_precollecte_m3_j[idx].sum()), 2),
                        "lon": float(np.average(dem.lon[idx])), "lat": float(np.average(dem.lat[idx])),
                        "raison": raison,
                    })
    for jr in jours:
        for a in jr.abandonnees:
            non_servis.append({**a, "jour": jr.jour})

    # ---------------------------------------------------------------- indicateurs
    tournees = [tt for jr in jours for tt in jr.tournees]
    couts = detail_couts(jours, params, n_jours, points)
    cout_jour = couts["total_j_fcfa"]
    cout_fixe_jour = couts["equipages_j_fcfa"]  # équipages, amortissement : une fois par camion et par jour
    cout_km_jour = couts["kilometres_j_fcfa"]  # carburant, entretien
    km_jour = sum(tt.km for tt in tournees) / n_jours
    collecte_t_jour = sum(tt.charge_t for tt in tournees) / n_jours
    cout_mensuel = cout_jour * 30
    vol_pre = float(dem.volume_precollecte_m3_j.sum())
    indic = {
        "population": int(dem.population.sum()),
        "production_t_j": round(float(dem.volume_m3_j.sum()) * params.dechets.densite_kg_m3 / 1000, 1),
        "precollecte_t_j": round(vol_pre * params.dechets.densite_kg_m3 / 1000, 1),
        "collecte_t_j": round(collecte_t_jour, 1),
        "couverture_precollecte": round(float(dem.volume_precollecte_m3_j[servi].sum()) / max(vol_pre, 1e-9), 3),
        "points": len(points), "points_nouveaux": sum(p["nouveau"] for p in points),
        "camions_disponibles": len(tr.camions_disponibles(params)),
        "camions_utilises_max": max((len(jr.tournees) for jr in jours), default=0),
        "km_j": round(km_jour, 1), "cout_j_fcfa": round(cout_jour), "cout_mensuel_fcfa": round(cout_mensuel),
        "cout_fixe_j_fcfa": round(cout_fixe_jour), "cout_km_j_fcfa": round(cout_km_jour),
        "budget_mensuel_fcfa": params.budget.mensuel_fcfa,
        "cout_par_tonne_fcfa": round(cout_jour / collecte_t_jour) if collecte_t_jour else None,
        "depotoirs_confirmes": len(depotoirs),
        "vehicules_uniques": len({tt.camion.id for tt in tournees}),
        "sorties_j": round(sum(tt.voyages for tt in tournees) / n_jours, 1),
        "arrets_j": round(sum(sum(a["type"] in ("point", "depotoir") for a in tt.arrets) for tt in tournees) / n_jours, 1),
    }

    # ---------------------------------------------------------------- contrôles de cohérence
    fermes = set(params.reseau.troncons_fermes)
    ids_dispo = {c.id for c in tr.camions_disponibles(params)}
    cap_point = params.points_regroupement.capacite_m3
    controles = [
        _ctrl("Capacité des points respectée", all(p["volume_m3_j"] * f <= cap_point + 1e-6 for p in points),
              f"remplissage max {max((p['remplissage'] for p in points), default=0):.0%}"),
        _ctrl("Capacité des camions respectée", all(_charges_ok(tt) for tt in tournees),
              "aucune charge à bord au-delà de la capacité"),
        _ctrl("Aucun camion en panne affecté", all(tt.camion.id in ids_dispo for tt in tournees),
              f"{indic['camions_utilises_max']} utilisés / {indic['camions_disponibles']} disponibles"),
        _ctrl("Aucun tronçon fermé emprunté", not fermes or not _utilise_fermes(tournees, r, fermes),
              f"{len(fermes)} tronçon(s) fermé(s)"),
        _ctrl("Durée de travail respectée",
              all(tt.duree_h <= params.flotte.heures_service + 1e-6 for tt in tournees),
              f"max {max((tt.duree_h for tt in tournees), default=0):.2f} h / {params.flotte.heures_service:g} h"),
        _ctrl("Budget mensuel respecté", cout_mensuel <= params.budget.mensuel_fcfa,
              f"{cout_mensuel / 1e6:.1f} M / {params.budget.mensuel_fcfa / 1e6:.1f} M FCFA"),
        _ctrl("Tous les besoins servis", not non_servis, f"{len(non_servis)} besoin(s) non servi(s), voir la liste"),
    ]
    duree = round(time.perf_counter() - t0, 2)
    controles.append(_ctrl("Temps de calcul < 30 s", duree < 30, f"{duree:.1f} s"))

    return {
        "scenario": scenario or "reference",
        "nom": params.meta.nom,
        "saison": params.reseau.saison.value,  # la simulation n'applique pas deux fois la baisse de vitesse
        "calcule_le": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "duree_s": duree,
        "chrono_s": chrono,
        "ia": {"prediction_depots": info_prediction, "candidats_supplementaires": len(supplementaires),
               "points_issus_de_l_ia": sum(1 for j in pl.ouverts if cands.nom[j].startswith("IA"))},
        "solveurs": {
            "placement": sorted({z.solveur for z in pl.zones}),
            "tournees": sorted({jr.solveur for jr in jours}),
        },
        "demande": {**dem.resume(), "perimetre": origine_perimetre, "reseau": r.source},
        "points": points,
        "jours": [{
            "jour": jr.jour, "solveur": jr.solveur,
            "tournees": [{
                "camion": tt.camion.id, "type": tt.camion.type, "capacite_t": tt.camion.capacite_t,
                "duree_h": tt.duree_h, "charge_t": tt.charge_t, "voyages": tt.voyages, "km": tt.km,
                "cout_fcfa": tt.cout_fcfa, "arrets": tt.arrets, "geometrie": tt.geometrie,
                # Détail explicable : équipage (une fois par jour) + km × tarif kilométrique.
                "cout_equipage_fcfa": round(tt.camion.cout_jour_fcfa), "cout_km_fcfa": round(tt.km * tt.camion.cout_km_fcfa),
                "tarif_km_fcfa": tt.camion.cout_km_fcfa,
            } for tt in jr.tournees],
        } for jr in jours],
        "non_servis": non_servis,
        "indicateurs": indic,
        "couts": couts,
        "controles": controles,
    }


def detail_couts(jours, params: Parametres, n_jours: int, points: list[dict]) -> dict[str, Any]:
    """Coût moyen d'une journée de tournées, décomposé et explicable à la main.

    - Équipages (coût fixe journalier du camion : chauffeur, ripeurs, amortissement) : facturé UNE fois par
      camion et par jour, quel que soit son nombre de sorties (voyages au CTVD).
    - Kilomètres : distance parcourue × coût kilométrique du type de camion (carburant, entretien).
    - Moyenne sur les `n_jours` du cycle de vidage (un point est vidé tous les n jours).
    - L'investissement des points de regroupement est un coût PONCTUEL, présenté à part (non inclus).
    - Les coûts du simulateur (réparations, traitement au CTVD, Laabal, location) sont calculés par la
      simulation, pas ici."""
    camions_jour: dict[tuple[int, str], float] = {}
    km_fcfa = 0.0
    doublons = 0
    par_type: dict[str, dict[str, float]] = {}
    for jr in jours:
        for tt in jr.tournees:
            cle = (jr.jour, tt.camion.id)
            if cle in camions_jour:
                doublons += 1  # un camion présent deux fois le même jour ne paie pas deux équipages
            camions_jour[cle] = tt.camion.cout_jour_fcfa
            km_fcfa += tt.km * tt.camion.cout_km_fcfa
            t = par_type.setdefault(tt.camion.type, {"camions_jour": 0, "km": 0.0, "sorties": 0, "tonnes": 0.0})
            t["km"] += tt.km
            t["sorties"] += tt.voyages
            t["tonnes"] += tt.charge_t
    for (_, cid), _cout in camions_jour.items():
        typ = cid.rsplit("-", 1)[0]
        par_type.setdefault(typ, {"camions_jour": 0, "km": 0.0, "sorties": 0, "tonnes": 0.0})["camions_jour"] += 1
    equipages = sum(camions_jour.values()) / n_jours
    kilometres = km_fcfa / n_jours
    total = equipages + kilometres
    tonnes = sum(tt.charge_t for jr in jours for tt in jr.tournees) / n_jours
    confirmes = set(params.meta.confirmes)
    statut = "confirme" if "flotte.types" in confirmes or "flotte" in confirmes else "provisoire"
    tarifs = [{"type": t.type, "cout_jour_fcfa": t.cout_jour_fcfa, "cout_km_fcfa": t.cout_km_fcfa,
               "capacite_t": t.capacite_t, "statut": statut} for t in params.flotte.types]
    nouveaux = sum(1 for p in points if not p.get("existant"))
    return {
        "perimetre": "Toute la commune", "jours_cycle": n_jours,
        "methode": "Moyenne par jour sur le cycle de vidage ; équipage compté une fois par camion et par jour.",
        "equipages_j_fcfa": round(equipages), "kilometres_j_fcfa": round(kilometres), "total_j_fcfa": round(total),
        "tonnes_j": round(tonnes, 2),
        "cout_par_tonne_fcfa": round(total / tonnes) if tonnes > 0 else None,
        "cout_par_tonne_motif": None if tonnes > 0 else "Aucune tonne collectée : coût par tonne non défini.",
        "camions_jour": len(camions_jour), "doublons_facturation_evites": doublons,
        "par_type": [{"type": k, "camions_jour": int(v["camions_jour"]), "km": round(v["km"], 1),
                      "sorties": int(v["sorties"]), "tonnes": round(v["tonnes"], 2)} for k, v in sorted(par_type.items())],
        "tarifs": tarifs, "source_tarifs": "params/base.yaml (+ réglages de la mairie s'ils existent)",
        "investissement_points": {"points_a_installer": nouveaux,
                                  "cout_unitaire_fcfa": params.points_regroupement.cout_installation_fcfa,
                                  "total_fcfa": round(nouveaux * params.points_regroupement.cout_installation_fcfa),
                                  "note": "Coût ponctuel d'aménagement, non inclus dans le coût journalier."},
        "simulateur": "Réparations, traitement au CTVD, brigade Laabal et location : voir la page Simulation.",
    }


def _ctrl(nom: str, ok: bool, detail: str) -> dict:
    return {"nom": nom, "ok": bool(ok), "detail": detail}


def _charges_ok(tt: tr.Tournee) -> bool:
    return all(a.get("charge_bord_t", 0) <= tt.camion.capacite_t + 1e-6 for a in tt.arrets)


def _utilise_fermes(tournees, r: rs.Reseau, fermes: set[int]) -> bool:
    """Vrai si un arc emprunté appartient à une voie fermée (vérification a posteriori, indépendante du solveur)."""
    ids = np.asarray(sorted(fermes), dtype=np.int64)
    return any(np.isin(r.way_id[np.asarray(tt.arcs, dtype=np.int64)], ids).any() for tt in tournees if tt.arcs)


# ---------------------------------------------------------------------- persistance


def enregistrer(cx: sqlite3.Connection, plan: dict) -> int:
    cur = cx.execute("INSERT INTO plans (scenario, calcule_le, plan_json) VALUES (?,?,?)",
                     (plan["scenario"], plan["calcule_le"], json.dumps(plan, ensure_ascii=False)))
    return int(cur.lastrowid)


def dernier(cx: sqlite3.Connection) -> dict | None:
    ligne = cx.execute("SELECT id, plan_json FROM plans ORDER BY id DESC LIMIT 1").fetchone()
    if not ligne:
        return None
    return {"id": ligne["id"], **json.loads(ligne["plan_json"])}


def resume_diff(avant: dict | None, apres: dict) -> dict | None:
    """Différence de plan (stabilité) : points ajoutés / retirés / conservés."""
    if not avant:
        return None
    a = {(round(p["lon"], 5), round(p["lat"], 5)) for p in avant.get("points", [])}
    b = {(round(p["lon"], 5), round(p["lat"], 5)) for p in apres["points"]}
    return {"plan_precedent": avant.get("id"), "conserves": len(a & b), "ajoutes": len(b - a), "retires": len(a - b),
            "part_conservee": round(len(a & b) / max(len(a), 1), 3)}


"""Construction de la zone simulée (arrondissement ou commune) à partir du dernier plan de référence.

- Quartiers = points de regroupement du plan dans la zone (population desservie, distance moyenne) :
  origine `estimee` (demande calée sur Open Buildings, paramètres provisoires).
- Population non desservie par le plan dans la zone = un quartier sans point (dépôts sauvages assurés).
- Flotte, budget, capacité Laabal et stock sauvage initial = parts communales au prorata du volume de la zone.
- Sans plan en base : jeu FACTICE pour Baskuy (12 quartiers), étiqueté `synthetique`, pour que l'interface
  reste démontrable même si aucune donnée n'est disponible.
"""

from __future__ import annotations

import json
import math
import sqlite3

from app.params.loader import charger
from app.simulation_mesa.modele import Quartier, Zone

TOUTE_LA_COMMUNE = "Toute la commune"
CENTRE_BASKUY = (-1.5197, 12.3714)


def _dernier_plan(cx: sqlite3.Connection | None) -> dict | None:
    if cx is None:
        return None
    r = (cx.execute("SELECT id, plan_json FROM plans WHERE scenario = 'reference' ORDER BY id DESC LIMIT 1").fetchone()
         or cx.execute("SELECT id, plan_json FROM plans ORDER BY id DESC LIMIT 1").fetchone())
    return {"id": r["id"], **json.loads(r["plan_json"])} if r else None


def zones_disponibles(cx: sqlite3.Connection | None) -> list[str]:
    plan = _dernier_plan(cx)
    noms = sorted({p["zone"] for p in plan["points"] if p.get("zone") and p["zone"] != "?"}) if plan else ["Baskuy"]
    return [TOUTE_LA_COMMUNE, *noms]


def zone_fictive(params=None) -> Zone:
    """12 quartiers autour du centre de Baskuy, ≈ 220 000 hab. — données FICTIVES de démonstration."""
    params = params or charger()
    quartiers = []
    for k in range(12):
        angle = 2 * math.pi * k / 12
        r = 0.006 + 0.004 * (k % 3)
        quartiers.append(Quartier(f"Quartier fictif {k + 1:02d}", CENTRE_BASKUY[0] + r * math.cos(angle),
                                  CENTRE_BASKUY[1] + r * math.sin(angle), 14000 + 2000 * (k % 4),
                                  250 + 120 * (k % 5), origine="synthetique"))
    quartiers.append(Quartier("Habitat hors de portée (fictif)", CENTRE_BASKUY[0] + 0.02, CENTRE_BASKUY[1] - 0.015,
                              15000, 2000, a_un_point=False, origine="synthetique"))
    part = sum(q.population for q in quartiers) / params.population.total
    return _zone("Baskuy", quartiers, part, params, "synthetique", "Jeu factice de démonstration (aucun plan en base)")


def _zone(nom: str, quartiers: list[Quartier], part: float, params, origine: str, source: str,
          tournees: list[dict] | None = None) -> Zone:
    flotte = sum(t.nombre - t.en_panne for t in params.flotte.types)
    return Zone(
        nom=nom, quartiers=quartiers, nb_camions=max(1, math.ceil(flotte * part)),
        budget_mensuel_fcfa=params.budget.mensuel_fcfa * part,
        laabal_m3_jour=params.laabal.effectif * params.laabal.capacite_m3_agent_jour * part,
        stock_sauvage_initial_m3=params.simulation.stock_sauvage_initial_m3 * part,
        origine=origine, source=source, tournees=tournees,
    )


def zone_depuis_plan(cx: sqlite3.Connection | None, arrondissement: str) -> Zone:
    params = charger()
    plan = _dernier_plan(cx)
    if plan is None:
        return zone_fictive(params)
    commune = arrondissement == TOUTE_LA_COMMUNE
    points = [p for p in plan["points"] if commune or p.get("zone") == arrondissement]
    if not points:
        return zone_fictive(params)
    quartiers = [Quartier(p["id"], p["lon"], p["lat"], float(p["population"]), float(p.get("distance_moy_m") or 400))
                 for p in points]
    hors = [n for n in plan.get("non_servis", []) if n.get("type") == "mailles" and (commune or n.get("zone") == arrondissement)]
    for k, n in enumerate(hors):
        if n.get("population"):
            quartiers.append(Quartier(f"Non desservi {k + 1} ({n.get('zone')})", n["lon"], n["lat"], float(n["population"]),
                                      2000.0, a_un_point=False))
    pop_zone = sum(q.population for q in quartiers)
    part = pop_zone / max(plan["indicateurs"]["population"], 1)
    noms = {p["id"] for p in points}
    tournees = [{"jour": j["jour"] + 1, "camion": t["camion"], "geometrie": t["geometrie"]}
                for j in plan["jours"] for t in j["tournees"]
                if len(t.get("geometrie") or []) >= 2 and any(a.get("nom") in noms for a in t["arrets"])]
    return _zone(arrondissement, quartiers, part, params, "estimee",
                 f"Plan n°{plan['id']} ({plan.get('scenario')}), demande {plan['demande'].get('methode')}", tournees)

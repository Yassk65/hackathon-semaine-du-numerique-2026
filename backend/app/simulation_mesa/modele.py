"""Modèle Mesa : une journée = événements datés → mairie → ménages → pré-collecteurs → camions → Laabal → KPI.

Graine fixe (NumPy) : deux scénarios lancés avec la même graine subissent les mêmes aléas, ce qui rend la
comparaison équitable. Le bilan matière est contrôlé chaque jour (écart enregistré dans les KPI).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import mesa
import numpy as np

from app.simulation_mesa.agents import (BrigadeLaabalAgent, CamionAgent, MairieAgent, MenageGroupAgent,
                                        PointRegroupementAgent, PreCollecteurAgent)
from app.simulation_mesa.schemas import (Evenement, EvenementBudget, EvenementPanne, EvenementPluies,
                                         EvenementQuartier, ParametresSimulation)


@dataclass
class Quartier:
    """Un quartier (agrégat de ménages) et son point de regroupement, tel que fourni par le plan ou le jeu factice."""

    nom: str
    lon: float
    lat: float
    population: float
    distance_point_m: float
    a_un_point: bool = True
    origine: str = "estimee"


@dataclass
class Zone:
    nom: str
    quartiers: list[Quartier]
    nb_camions: int
    budget_mensuel_fcfa: float
    laabal_m3_jour: float
    stock_sauvage_initial_m3: float
    origine: str  # origine des données d'entrée : estimee (plan) ou synthetique (jeu factice)
    source: str
    tournees: list[dict] | None = None


class ModeleOuagaMesa(mesa.Model):
    def __init__(self, p: ParametresSimulation, zone: Zone, evenements: list[Evenement], graine: int) -> None:
        super().__init__(rng=graine)
        self.p = p
        self.zone = zone
        self.evenements = sorted(evenements, key=lambda e: e.jour)
        self.rng = np.random.default_rng(graine)
        self.jour = 0
        self.budget_mensuel = p.budget_mensuel_fcfa or zone.budget_mensuel_fcfa
        self.pluie: EvenementPluies | None = None
        self.motif_saturation = "Point saturé : capacité ou fréquence de vidage insuffisante"
        self.stock_sauvage_m3 = p.stock_sauvage_initial_m3 if p.stock_sauvage_initial_m3 is not None \
            else zone.stock_sauvage_initial_m3
        self.stock_sauvage_ref_m3 = max(self.stock_sauvage_m3, 50.0)
        self.journal: list[str] = []
        self.depenses: dict[str, float] = defaultdict(float)
        self.non_servis_cumul: dict[str, float] = defaultdict(float)
        self.non_servis_jours: dict[str, int] = defaultdict(int)
        self._non_servis_jour: set[str] = set()
        self.series: dict[str, list[float]] = defaultdict(list)
        self.ecart_bilan_max = 0.0

        population_base = sum(q.population for q in zone.quartiers) or 1.0
        echelle = (p.population / population_base) if p.population else 1.0
        for q in zone.quartiers:
            self._ajouter_quartier(q.nom, q.lon, q.lat, q.population * echelle, q.distance_point_m, q.a_un_point,
                                   q.origine)
        n_camions = p.nb_camions if p.nb_camions is not None else zone.nb_camions
        for k in range(n_camions):
            CamionAgent(self, f"C{k + 1:02d}")
        MairieAgent(self)
        BrigadeLaabalAgent(self, p.laabal_capacite_m3_jour if p.laabal_capacite_m3_jour is not None
                           else zone.laabal_m3_jour)
        self.stock_initial = self._stocks()

    # ------------------------------------------------------------------ accès et utilitaires

    def points(self) -> list[PointRegroupementAgent]:
        return list(self.agents_by_type.get(PointRegroupementAgent, []))

    def camions(self) -> list[CamionAgent]:
        return list(self.agents_by_type.get(CamionAgent, []))

    def groupes(self) -> list[MenageGroupAgent]:
        return list(self.agents_by_type.get(MenageGroupAgent, []))

    def _ajouter_quartier(self, nom: str, lon: float, lat: float, population: float, distance: float,
                          a_un_point: bool, origine: str) -> None:
        point = PointRegroupementAgent(self, nom, lon, lat, self.p.capacite_point_m3, origine) if a_un_point else None
        g = MenageGroupAgent(self, nom, population, distance, point, self.p.taux_abonnement, origine)
        PreCollecteurAgent(self, g)

    def ajouter_camion_loue(self) -> CamionAgent:
        return CamionAgent(self, f"L{sum(c.loue for c in self.camions()) + 1:02d}", loue=True)

    def journaliser(self, texte: str) -> None:
        self.journal.append(f"J{self.jour} · {texte}")

    def depenser(self, poste: str, montant: float) -> None:
        self.depenses[poste] += montant

    def depenses_total(self) -> float:
        return float(sum(self.depenses.values()))

    def non_servi(self, motif: str, volume: float) -> None:
        if volume <= 1e-9:
            return
        self.non_servis_cumul[motif] += volume
        self._non_servis_jour.add(motif)

    def facteur_production(self) -> float:
        return 1 + self.pluie.hausse_volumes if self.pluie else 1.0

    def facteur_transport(self) -> float:
        return 1 - self.pluie.baisse_vitesse if self.pluie else 1.0

    def facteur_precollecte(self) -> float:
        return 1 - 0.6 * self.pluie.baisse_vitesse if self.pluie else 1.0

    def _stocks(self) -> float:
        return sum(g.attente_m3 for g in self.groupes()) + sum(pt.stock_m3 for pt in self.points())

    # ------------------------------------------------------------------ événements (§12)

    def _appliquer_evenements(self) -> None:
        if self.pluie and self.pluie.fin is not None and self.jour > self.pluie.fin:
            for pt in self.points():
                pt.accessible = True
            self.pluie = None
            self.journaliser("Fin de la saison des pluies : tous les points redeviennent accessibles.")
        for e in self.evenements:
            if e.jour != self.jour:
                continue
            if isinstance(e, EvenementPanne):
                touches = [c for c in self.camions() if c.disponible and not c.loue][:e.camions]
                for c in touches:
                    c.panne_jusqua = self.jour + e.duree_jours - 1
                self.journaliser(f"Panne imposée : {len(touches)} camion(s) pendant {e.duree_jours} j.")
            elif isinstance(e, EvenementPluies):
                self.pluie = e
                points = self.points()
                n = int(round(e.part_points_inaccessibles * len(points)))
                for i in self.rng.choice(len(points), size=n, replace=False) if n else []:
                    points[int(i)].accessible = False
                self.journaliser(f"Saison des pluies : volumes +{e.hausse_volumes:.0%}, transport −{e.baisse_vitesse:.0%}, "
                                 f"{n} point(s) inaccessible(s).")
            elif isinstance(e, EvenementQuartier):
                if e.polygone:
                    lon = float(np.mean([s[0] for s in e.polygone]))
                    lat = float(np.mean([s[1] for s in e.polygone]))
                else:
                    ref = self.points()[0] if self.points() else None
                    lon, lat = (ref.lon + 0.01, ref.lat + 0.01) if ref else (-1.52, 12.37)
                self._ajouter_quartier(e.nom, lon, lat, e.population, e.distance_point_m, e.point_dedie, "synthetique")
                self.journaliser(f"Nouveau quartier « {e.nom} » : {e.population} hab., "
                                 f"{'point dédié' if e.point_dedie else 'sans point dédié'}.")
            elif isinstance(e, EvenementBudget):
                self.budget_mensuel *= e.facteur
                retires = [c for c in self.camions() if not c.retire and not c.loue][:e.camions_retires]
                for c in retires:
                    c.retire = True
                self.journaliser(f"Contrainte budgétaire : budget ×{e.facteur:g}, {len(retires)} camion(s) retiré(s).")

    # ------------------------------------------------------------------ une journée

    def step(self) -> None:
        self.jour += 1
        self.flux = defaultdict(float)
        self.compteurs = defaultdict(float)
        self._non_servis_jour = set()
        stocks_avant = self._stocks()
        self._appliquer_evenements()
        for classe in (MairieAgent, MenageGroupAgent, PreCollecteurAgent, CamionAgent, PointRegroupementAgent,
                       BrigadeLaabalAgent):
            if classe is BrigadeLaabalAgent:  # les dépôts du jour s'ajoutent avant le passage de la brigade
                self.stock_sauvage_m3 += self.flux["sauvage"]
            if classe in self.agents_by_type:
                self.agents_by_type[classe].do("step")
        for motif in self._non_servis_jour:
            self.non_servis_jours[motif] += 1
        # Bilan matière : produit = collecté + sauvage + autre + variation des stocks (attente, points).
        f = self.flux
        ecart = f["produit"] - (f["collecte"] + f["sauvage"] + f["autre"] + self._stocks() - stocks_avant)
        self.ecart_bilan_max = max(self.ecart_bilan_max, abs(ecart))
        self._enregistrer()

    def _enregistrer(self) -> None:
        p, f, c, s = self.p, self.flux, self.compteurs, self.series
        t = p.densite_kg_m3 / 1000
        population = sum(g.population for g in self.groupes()) or 1.0
        s["produits_t"].append(f["produit"] * t)
        s["precollectes_t"].append(f["precollecte"] * t)
        s["collectes_t"].append(f["collecte"] * t)
        s["resorbes_t"].append(f["resorbe"] * t)
        s["sauvages_ajoutes_t"].append(f["sauvage"] * t)
        s["stock_sauvage_t"].append(self.stock_sauvage_m3 * t)
        s["depotoirs_actifs"].append(self.stock_sauvage_m3 / p.volume_depotoir_m3)
        s["taux_abonnement_pct"].append(100 * sum(g.population * g.taux_abonnement for g in self.groupes()) / population)
        s["couverture_pct"].append(100 * (f["precollecte"] + f["apport_point"]) / f["produit"] if f["produit"] else 0.0)
        s["points_satures"].append(float(sum(pt.sature for pt in self.points())))
        s["camions_disponibles"].append(float(sum(cm.disponible for cm in self.camions())))
        s["tournees_non_assurees"].append(c["tournees_non_assurees"])
        s["km"].append(c["km"])
        s["depenses_cumulees_fcfa"].append(self.depenses_total())
        collecte_cumul_t = sum(s["collectes_t"])
        s["cout_par_tonne_fcfa"].append(self.depenses_total() / collecte_cumul_t if collecte_cumul_t else 0.0)
        s["budget_utilise_pct"].append(100 * self.depenses_total() / (self.budget_mensuel / 30 * self.jour))

    def lancer(self) -> None:
        for _ in range(self.p.duree_jours):
            self.step()

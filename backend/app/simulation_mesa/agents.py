"""Agents Mesa du simulateur (contexte.md §8). Un pas = une journée.

Flux de déchets (bilan matière vérifié chaque jour par le modèle) :

    ménages ──(abonnés)──► attente ──► pré-collecteur ──► point de regroupement ──► camion ──► CTVD
       └──(non abonnés)──► apport volontaire au point │ dépôt sauvage │ autre (brûlage, enfouissement)
    point saturé ──débordement──► dépôt sauvage ◄── résorption par la brigade Laabal

Les volumes sont en m³ (les tonnes s'obtiennent avec la densité).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import mesa
import numpy as np

if TYPE_CHECKING:
    from app.simulation_mesa.modele import ModeleOuagaMesa

RETARD_TOLERE_JOURS = 3  # au-delà, une part des déchets des abonnés en attente part en dépôt sauvage
DISTANCE_APPORT_M = 400  # un non-abonné porte lui-même ses déchets au point s'il est assez proche


class PointRegroupementAgent(mesa.Agent):
    """Stocke les déchets, suit son remplissage, sature (≥ 80 %) et déborde au-delà de sa capacité."""

    def __init__(self, model: ModeleOuagaMesa, nom: str, lon: float, lat: float, capacite_m3: float,
                 origine: str = "estimee") -> None:
        super().__init__(model)
        self.nom, self.lon, self.lat, self.capacite_m3, self.origine = nom, lon, lat, capacite_m3, origine
        self.stock_m3 = 0.0
        self.dernier_vidage = 0
        self.accessible = True
        self.deborde_m3 = 0.0  # débordement du jour

    @property
    def remplissage(self) -> float:
        return self.stock_m3 / self.capacite_m3

    @property
    def sature(self) -> bool:
        return self.remplissage >= 0.8

    def deposer(self, volume: float) -> float:
        """Ajoute un volume ; renvoie ce qui déborde (et part en dépôt sauvage au pied du point)."""
        place = max(self.capacite_m3 - self.stock_m3, 0.0)
        entre = min(volume, place)
        self.stock_m3 += entre
        deborde = volume - entre
        self.deborde_m3 += deborde
        return deborde

    def step(self) -> None:  # le débordement est compté le jour même par le modèle puis remis à zéro
        self.deborde_m3 = 0.0


class MenageGroupAgent(mesa.Agent):
    """Ménages d'un quartier (agrégés par point de regroupement pour la performance)."""

    def __init__(self, model: ModeleOuagaMesa, nom: str, population: float, distance_point_m: float,
                 point: PointRegroupementAgent | None, taux_abonnement: float, origine: str = "estimee") -> None:
        super().__init__(model)
        self.nom, self.population, self.distance_point_m, self.point = nom, population, distance_point_m, point
        self.taux_abonnement = taux_abonnement
        self.origine = origine
        self.attente_m3 = 0.0  # déchets des abonnés en attente du pré-collecteur
        self.qualite_service = 1.0  # part de la demande pré-collectée (moyenne glissante)
        self.precollecteur: PreCollecteurAgent | None = None

    def step(self) -> None:
        m = self.model
        p = m.p
        prod = self.population * p.production_kg_hab_jour * m.facteur_production() / p.densite_kg_m3
        m.flux["produit"] += prod
        abonnes = prod * self.taux_abonnement
        self.attente_m3 += abonnes
        reste = prod - abonnes
        # Non-abonnés : apport volontaire si le point est proche, accessible et pas saturé ; sinon dépôt sauvage
        # (propension majorée par la distance et par les dépotoirs voisins) ; le reste est brûlé ou enfoui.
        if self.point is not None and self.point.accessible and not self.point.sature \
                and self.distance_point_m <= DISTANCE_APPORT_M:
            apport = reste * 0.4
            deborde = self.point.deposer(apport)
            m.flux["sauvage"] += deborde
            if deborde > 0:
                m.non_servi(m.motif_saturation, deborde)
            m.flux["apport_point"] += apport
            reste -= apport
        pression = min(1.0, m.stock_sauvage_m3 / max(m.stock_sauvage_ref_m3, 1.0))
        distance = min(1.0, self.distance_point_m / 1500)
        part_sauvage = min(1.0, p.propension_depot_sauvage * (0.7 + 0.3 * distance + 0.3 * pression))
        m.flux["sauvage"] += reste * part_sauvage
        m.flux["autre"] += reste * (1 - part_sauvage)
        m.non_servi("Ménages non abonnés sans solution de collecte", reste * part_sauvage)
        # Retard de pré-collecte au-delà du délai toléré : une part de l'attente part en dépôt sauvage.
        if self.attente_m3 > abonnes * RETARD_TOLERE_JOURS:
            perdu = (self.attente_m3 - abonnes * RETARD_TOLERE_JOURS) * 0.3
            self.attente_m3 -= perdu
            m.flux["sauvage"] += perdu
            m.non_servi("Pré-collecte insuffisante (retard)", perdu)
        # Évolution de l'abonnement (une fois par semaine) : tarif, distance, qualité du service, voisinage.
        if m.jour % 7 == 0:
            cible = (p.taux_abonnement
                     + 0.15 * (p.prix_reference_fcfa - p.prix_abonnement_fcfa) / p.prix_reference_fcfa
                     - 0.10 * min(self.distance_point_m / 1000, 1.5)
                     + 0.25 * (self.qualite_service - 0.85))
            cible = float(np.clip(cible, 0.02, 0.95))
            self.taux_abonnement += 0.25 * (cible - self.taux_abonnement)


class PreCollecteurAgent(mesa.Agent):
    """Collecte chez les abonnés d'un quartier et livre au point, selon capacité, rotations et rentabilité."""

    def __init__(self, model: ModeleOuagaMesa, menages: MenageGroupAgent) -> None:
        super().__init__(model)
        self.menages = menages
        menages.precollecteur = self
        abonnes = menages.population / model.p.taille_menage * menages.taux_abonnement
        self.equipes = max(1, round(abonnes / model.p.abonnes_par_precollecteur))
        self.jours_deficit = 0

    def capacite_m3(self) -> float:
        return self.equipes * self.model.p.capacite_precollecte_m3_jour * self.model.facteur_precollecte()

    def step(self) -> None:
        m, g = self.model, self.menages
        collecte = min(g.attente_m3, self.capacite_m3())
        demande = g.attente_m3
        g.attente_m3 -= collecte
        g.qualite_service = 0.8 * g.qualite_service + 0.2 * (collecte / demande if demande > 1e-9 else 1.0)
        m.flux["precollecte"] += collecte
        point = g.point
        if point is None or not point.accessible:
            m.flux["sauvage"] += collecte * 0.5  # sans point utilisable : déversement en chemin
            g.attente_m3 += collecte * 0.5
            m.non_servi("Point de regroupement absent ou inaccessible", collecte * 0.5)
        else:
            deborde = point.deposer(collecte)
            m.flux["sauvage"] += deborde
            if deborde > 0:
                m.non_servi(m.motif_saturation, deborde)
        # Rentabilité mensuelle : trop peu d'abonnés par équipe → une équipe arrête ; marge → une équipe de plus.
        if m.jour % 30 == 0:
            abonnes = g.population / m.p.taille_menage * g.taux_abonnement
            par_equipe = abonnes / self.equipes
            if par_equipe < m.p.seuil_rentabilite_abonnes and self.equipes > 1:
                self.equipes -= 1
            elif par_equipe > m.p.abonnes_par_precollecteur * 1.2:
                self.equipes += 1


class CamionAgent(mesa.Agent):
    """Exécute les vidages de points assignés par la mairie ; capacité, voyages, pannes aléatoires ou imposées."""

    def __init__(self, model: ModeleOuagaMesa, ident: str, loue: bool = False) -> None:
        super().__init__(model)
        self.ident, self.loue = ident, loue
        self.panne_jusqua = 0  # jour inclus
        self.retire = False
        self.affectes: list[PointRegroupementAgent] = []

    @property
    def disponible(self) -> bool:
        return not self.retire and self.model.jour > self.panne_jusqua

    def step(self) -> None:
        m, p = self.model, self.model.p
        if self.retire:
            return
        if self.disponible and not self.loue and m.rng.random() < p.taux_panne_journalier:
            self.panne_jusqua = m.jour + int(m.rng.integers(1, 5)) - 1
            m.journaliser(f"Panne aléatoire du camion {self.ident} ({self.panne_jusqua - m.jour + 1} j).")
        if not self.disponible:
            if self.affectes:
                m.compteurs["tournees_non_assurees"] += 1
            self.affectes = []
            return
        if not self.affectes:
            return
        capacite_m3 = p.capacite_camion_t * 1000 / p.densite_kg_m3 * p.voyages_max_jour * m.facteur_transport()
        charge, voyages = 0.0, 0
        for point in self.affectes:
            if charge >= capacite_m3 - 1e-9:
                break
            pris = min(point.stock_m3, capacite_m3 - charge)
            point.stock_m3 -= pris
            point.dernier_vidage = m.jour
            charge += pris
        voyages = max(1, int(np.ceil(charge / max(capacite_m3 / p.voyages_max_jour, 1e-9))))
        m.flux["collecte"] += charge
        km = voyages * p.distance_voyage_km / m.facteur_transport()
        m.compteurs["km"] += km
        m.depenser("camions", (p.cout_location_jour_fcfa if self.loue else p.cout_jour_camion_fcfa) + km * p.cout_km_fcfa)
        m.depenser("traitement", charge * p.densite_kg_m3 / 1000 * p.cout_traitement_t_fcfa)
        self.affectes = []


class BrigadeLaabalAgent(mesa.Agent):
    """Résorbe les dépôts sauvages confirmés selon sa capacité journalière (renfort possible en crise)."""

    def __init__(self, model: ModeleOuagaMesa, capacite_m3_jour: float) -> None:
        super().__init__(model)
        self.capacite_m3_jour = capacite_m3_jour

    def step(self) -> None:
        m = self.model
        capacite = self.capacite_m3_jour * (1 + m.p.renfort_laabal)
        resorbe = min(m.stock_sauvage_m3, capacite)
        m.stock_sauvage_m3 -= resorbe
        m.flux["resorbe"] += resorbe
        m.depenser("laabal", resorbe * 1500)  # coût par m³ nettoyé (travaux d'intérêt communautaire, matériel)


class MairieAgent(mesa.Agent):
    """Affecte la flotte aux points dus ou saturés, suit le budget et mobilise des locations si c'est permis."""

    def __init__(self, model: ModeleOuagaMesa) -> None:
        super().__init__(model)
        self.mode_economie = False

    def step(self) -> None:
        m, p = self.model, self.model.p
        camions = [c for c in m.camions() if c.disponible]
        dus = [pt for pt in m.points() if pt.accessible and pt.stock_m3 > 1e-6
               and (m.jour - pt.dernier_vidage >= p.frequence_passage_jours or pt.sature)]
        dus.sort(key=lambda pt: -pt.remplissage)
        # Budget : au-delà du rythme de dépense prévu, mode économie (seulement les points saturés).
        prorata = p_budget_jour(m) * m.jour
        self.mode_economie = m.depenses_total() > prorata * 1.05
        if self.mode_economie:
            dus = [pt for pt in dus if pt.sature]
        satures = sum(pt.sature for pt in dus)
        if p.location_active and satures > len(camions) * 2 and not self.mode_economie:
            loue = m.ajouter_camion_loue()
            camions.append(loue)
            m.journaliser(f"Location d'un camion ({satures} points saturés).")
        capacite_m3 = p.capacite_camion_t * 1000 / p.densite_kg_m3 * p.voyages_max_jour * m.facteur_transport()
        i = 0
        for c in camions:
            charge = 0.0
            while i < len(dus) and charge < capacite_m3:
                c.affectes.append(dus[i])
                charge += dus[i].stock_m3
                i += 1
        # Cause des débordements du lendemain : les points dus non servis aujourd'hui saturent.
        if i < len(dus):
            m.motif_saturation = ("Point saturé : budget en mode économie" if self.mode_economie
                                  else "Point saturé : flotte disponible insuffisante")
        else:
            m.motif_saturation = "Point saturé : capacité ou fréquence de vidage insuffisante"
        m.compteurs["points_dus_non_servis"] += len(dus) - i


def p_budget_jour(m: ModeleOuagaMesa) -> float:
    return m.budget_mensuel / 30.0

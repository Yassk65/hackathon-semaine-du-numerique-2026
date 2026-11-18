"""Schéma de données du moteur de simulation multi-acteurs (contexte.md §6, §8, §12).

Entrées validées (Pydantic v2) : paramètres d'un scénario + événements datés.
Sorties : KPI journaliers et cumulés (moyenne, P10, P90 sur N répétitions), volumes non servis avec motif,
origine explicite de chaque donnée (`terrain`, `estimee`, `synthetique`).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Origine = Literal["terrain", "estimee", "synthetique"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------------- paramètres (§6)

class ParametresSimulation(Strict):
    """Paramètres clés d'un scénario. Valeurs par défaut = `params/base.yaml` (« à confirmer avec la mairie »)."""

    arrondissement: str = Field("Baskuy", description="Arrondissement simulé ; « Toute la commune » pour la ville.")
    population: int | None = Field(None, gt=0, description="Population de la zone ; défaut : estimation du plan.")
    taille_menage: float = Field(5.0, gt=0)
    production_kg_hab_jour: float = Field(0.6, gt=0, le=5)
    densite_kg_m3: float = Field(400, gt=0)
    taux_abonnement: float = Field(0.40, ge=0, le=1, description="Part initiale des ménages abonnés à la pré-collecte.")
    prix_abonnement_fcfa: float = Field(1500, ge=0, description="Tarif mensuel de la pré-collecte.")
    prix_reference_fcfa: float = Field(1500, gt=0)
    propension_depot_sauvage: float = Field(0.35, ge=0, le=1, description="Part des déchets non collectés jetés en dépôt sauvage.")
    nb_camions: int | None = Field(None, ge=0, description="Camions affectés à la zone ; défaut : part de la flotte au prorata.")
    capacite_camion_t: float = Field(8, gt=0)
    voyages_max_jour: int = Field(3, ge=1)
    distance_voyage_km: float = Field(18, gt=0, description="Aller-retour moyen point → CTVD de Polesgo.")
    cout_km_fcfa: float = Field(900, ge=0)
    cout_jour_camion_fcfa: float = Field(60000, ge=0)
    cout_traitement_t_fcfa: float = Field(2000, ge=0)
    taux_panne_journalier: float = Field(0.03, ge=0, le=1)
    frequence_passage_jours: float = Field(2, gt=0, description="Intervalle cible entre deux vidages d'un point.")
    capacite_point_m3: float = Field(30, gt=0)
    capacite_precollecte_m3_jour: float = Field(2.4, gt=0, description="Par pré-collecteur (capacité × rotations).")
    abonnes_par_precollecteur: int = Field(150, gt=0)
    seuil_rentabilite_abonnes: int = Field(80, ge=0)
    budget_mensuel_fcfa: float | None = Field(None, gt=0, description="Budget de la zone ; défaut : part du budget communal.")
    laabal_capacite_m3_jour: float | None = Field(None, ge=0, description="Capacité de résorption de Laabal dans la zone.")
    renfort_laabal: float = Field(0.0, ge=0, le=3, description="Renfort de crise (part supplémentaire de capacité).")
    location_active: bool = Field(False, description="La mairie peut louer des camions si des points saturent.")
    cout_location_jour_fcfa: float = Field(180000, ge=0)
    volume_depotoir_m3: float = Field(5, gt=0, description="Volume moyen d'un dépotoir (pour compter les dépotoirs actifs).")
    stock_sauvage_initial_m3: float | None = Field(None, ge=0)
    duree_jours: int = Field(90, ge=1, le=365)
    repetitions: int = Field(5, ge=1, le=50)
    graine: int = 42


# --------------------------------------------------------------------------- événements (§12)

class EvenementPanne(Strict):
    type: Literal["panne"] = "panne"
    jour: int = Field(ge=1)
    camions: int = Field(1, ge=1)
    duree_jours: int = Field(3, ge=1)


class EvenementPluies(Strict):
    type: Literal["pluies"] = "pluies"
    jour: int = Field(ge=1)
    fin: int | None = Field(None, ge=1, description="Dernier jour de pluie ; défaut : jusqu'à la fin.")
    hausse_volumes: float = Field(0.15, ge=0, le=1, description="Hausse de production (déchets humides, végétaux).")
    baisse_vitesse: float = Field(0.25, ge=0, le=0.9, description="Baisse de capacité de transport (vitesses).")
    part_points_inaccessibles: float = Field(0.15, ge=0, le=1, description="Points sur voies non revêtues impraticables.")


class EvenementQuartier(Strict):
    type: Literal["nouveau_quartier"] = "nouveau_quartier"
    jour: int = Field(ge=1)
    nom: str = "Nouveau quartier"
    population: int = Field(gt=0)
    polygone: list[tuple[float, float]] | None = Field(None, description="Anneau [lon, lat] (au moins 3 sommets).")
    distance_point_m: float = Field(600, gt=0, description="Distance moyenne des ménages au point le plus proche.")
    point_dedie: bool = Field(True, description="Un point de regroupement est installé dans le quartier.")

    @model_validator(mode="after")
    def _anneau(self) -> EvenementQuartier:
        if self.polygone is not None and len(self.polygone) < 3:
            raise ValueError("le polygone d'un quartier doit avoir au moins 3 sommets")
        return self


class EvenementBudget(Strict):
    type: Literal["budget"] = "budget"
    jour: int = Field(ge=1)
    facteur: float = Field(0.75, gt=0, le=2, description="Multiplicateur du budget mensuel (0,75 = −25 %).")
    camions_retires: int = Field(0, ge=0, description="Flotte contrainte : camions retirés durablement.")


Evenement = Annotated[EvenementPanne | EvenementPluies | EvenementQuartier | EvenementBudget,
                      Field(discriminator="type")]


class DemandeSimulation(Strict):
    parametres: ParametresSimulation = Field(default_factory=ParametresSimulation)
    evenements: list[Evenement] = Field(default_factory=list)


# --------------------------------------------------------------------------- sorties

class Intervalle(Strict):
    moyenne: float
    p10: float
    p90: float


class SerieJournaliere(Strict):
    nom: str
    unite: str
    moyenne: list[float]
    p10: list[float]
    p90: list[float]


class NonServi(Strict):
    motif: str
    volume_m3: float
    jours: int = Field(description="Nombre de jours où ce motif est apparu (moyenne des répétitions).")


class ResultatSimulation(Strict):
    arrondissement: str
    duree_jours: int
    repetitions: int
    graine: int
    duree_calcul_s: float
    origine: Origine = "estimee"
    origine_donnees_entree: Origine
    source_donnees: str
    kpis: dict[str, Intervalle]
    series: list[SerieJournaliere]
    non_servis: list[NonServi]
    journal: list[str]
    hypotheses: list[str]
    parametres: ParametresSimulation
    evenements: list[Evenement]
    geojson: dict

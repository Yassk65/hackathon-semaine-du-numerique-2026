"""Modèle des paramètres (source de vérité : `params/base.yaml`).

Chaque champ déclare son unité, sa source et son statut par défaut (« provisoire » =
à confirmer avec la mairie). Les valeurs, elles, ne vivent QUE dans le YAML : aucun
champ n'a de valeur par défaut ici, un paramètre manquant est une erreur explicite.

Pour marquer un paramètre comme confirmé sans toucher au code, ajouter son chemin
(ex. `flotte.types`) dans `meta.confirmes` du YAML.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain import Saison, StatutParametre, TypeDepot, Volume


def P(
    *,
    unite: str,
    source: str,
    description: str,
    statut: StatutParametre = StatutParametre.PROVISOIRE,
    **contraintes: Any,
) -> Any:
    """Champ documenté, obligatoire (pas de valeur par défaut)."""
    return Field(
        ...,
        description=description,
        json_schema_extra={"unite": unite, "source": source, "statut": statut.value},
        **contraintes,
    )


SRC_MAIRIE = "Hypothèse de départ — à confirmer avec la mairie"
SRC_EQUIPE = "Choix de l'équipe (réglage technique)"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- méta / zone


class Meta(Strict):
    nom: str = P(unite="-", source=SRC_EQUIPE, description="Nom lisible du jeu de paramètres.")
    version: int = P(unite="-", source=SRC_EQUIPE, description="Version du fichier, à incrémenter.", ge=1)
    graine: int = P(
        unite="-", source=SRC_EQUIPE,
        description="Graine aléatoire : même graine = mêmes événements simulés (comparaisons équitables).",
    )
    confirmes: list[str] = P(
        unite="chemins", source="Mairie",
        description="Chemins des paramètres confirmés avec la mairie (ex. `flotte.types`).",
    )


class Site(Strict):
    nom: str
    lon: float = Field(..., ge=-180, le=180)
    lat: float = Field(..., ge=-90, le=90)
    note: str = ""


class Zone(Strict):
    ville: str = P(unite="-", source=SRC_EQUIPE, description="Commune étudiée.")
    bbox: tuple[float, float, float, float] = P(
        unite="degrés WGS84 [ouest, sud, est, nord]",
        source="Emprise approximative de la commune — remplacée par les limites OSM dès qu'elles sont importées",
        description="Périmètre : tout signalement hors de cette emprise est rejeté.",
    )
    crs_metrique: str = P(
        unite="code EPSG", source=SRC_EQUIPE,
        description="Projection métrique pour les distances (UTM 30N couvre Ouagadougou).",
    )
    arrondissement_defaut: str = P(
        unite="-", source=SRC_EQUIPE, description="Arrondissement du plan détaillé imprimable."
    )

    @model_validator(mode="after")
    def _bbox_ordonnee(self) -> Zone:
        o, s, e, n = self.bbox
        if not (o < e and s < n):
            raise ValueError("bbox doit être [ouest, sud, est, nord] avec ouest<est et sud<nord")
        return self


# --------------------------------------------------------------------------- demande


class Population(Strict):
    total: int = P(
        unite="habitants", source=SRC_MAIRIE + " (ordre de grandeur RGPH 2019 projeté ; ce n'est pas un recensement)",
        description="Population totale utilisée pour caler la demande estimée à partir du bâti.", gt=0,
    )
    taille_menage: float = P(unite="personnes/ménage", source=SRC_MAIRIE, description="Taille moyenne d'un ménage.", gt=0)


class Dechets(Strict):
    production_kg_hab_jour: float = P(
        unite="kg/hab/jour", source=SRC_MAIRIE, description="Production moyenne de déchets ménagers.", gt=0, le=5
    )
    densite_kg_m3: float = P(
        unite="kg/m³", source=SRC_MAIRIE, description="Densité des déchets non compactés (conversion masse ↔ volume).", gt=0
    )
    facteur_saison_pluies: float = P(
        unite="multiplicateur", source=SRC_MAIRIE, description="Hausse de production/volume en saison des pluies.", ge=1
    )


class Abonnement(Strict):
    taux_initial: float = P(
        unite="part des ménages", source=SRC_MAIRIE, description="Part des ménages abonnés à la pré-collecte au départ.",
        ge=0, le=1,
    )
    prix_mensuel_fcfa: float = P(unite="FCFA/ménage/mois", source=SRC_MAIRIE, description="Prix de l'abonnement.", ge=0)
    sensibilite_prix: float = P(
        unite="par 1000 FCFA", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Baisse relative de la probabilité de s'abonner par tranche de 1000 FCFA.", ge=0,
    )
    sensibilite_distance: float = P(
        unite="par km", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Baisse relative de la probabilité de s'abonner par km jusqu'au point de regroupement.", ge=0,
    )
    prix_reference_fcfa: float = P(
        unite="FCFA/ménage/mois", source=SRC_MAIRIE,
        description="Prix auquel correspond `taux_initial` (référence de l'effet prix en simulation).", gt=0,
    )
    vitesse_adoption: float = P(
        unite="part/jour", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Part de l'écart au taux d'abonnement « désiré » comblée chaque jour (simulation).", ge=0, le=1,
    )
    propension_depot_sauvage: float = P(
        unite="part", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Part des déchets non collectés d'un ménage qui finit en dépotoir sauvage.", ge=0, le=1,
    )


# --------------------------------------------------------------------------- moyens


class PreCollecte(Strict):
    nb_precollecteurs: int = P(unite="équipes", source=SRC_MAIRIE, description="Nombre d'équipes de pré-collecte.", ge=0)
    capacite_m3: float = P(unite="m³/rotation", source=SRC_MAIRIE, description="Capacité d'une charrette ou d'un tricycle.", gt=0)
    rotations_jour: int = P(unite="rotations/jour", source=SRC_MAIRIE, description="Rotations par équipe et par jour.", ge=0)
    distance_max_km: float = P(
        unite="km", source=SRC_MAIRIE, description="Distance maximale ménage → point de regroupement pour une charrette.", gt=0
    )
    seuil_rentabilite_abonnes: int = P(
        unite="abonnés/équipe", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="En dessous, une équipe de pré-collecte cesse son activité.", ge=0,
    )


class PointsRegroupement(Strict):
    nb_max: int = P(unite="points", source=SRC_MAIRIE, description="Nombre maximal de points de regroupement (K).", ge=1)
    capacite_m3: float = P(unite="m³", source=SRC_MAIRIE, description="Capacité de stockage d'un point.", gt=0)
    cout_installation_fcfa: float = P(unite="FCFA", source=SRC_MAIRIE, description="Coût d'aménagement d'un point.", ge=0)
    existants: list[Site] = P(
        unite="sites", source="Mairie / terrain", description="Points déjà en service (gardés en priorité pour la stabilité)."
    )


class TypeCamion(Strict):
    type: str
    nombre: int = Field(..., ge=0)
    en_panne: int = Field(..., ge=0, description="Camions de ce type indisponibles (jamais affectés).")
    capacite_t: float = Field(..., gt=0)
    cout_km_fcfa: float = Field(..., ge=0)
    cout_jour_fcfa: float = Field(..., ge=0, description="Coût fixe journalier (chauffeur, équipe).")

    @model_validator(mode="after")
    def _pannes(self) -> TypeCamion:
        if self.en_panne > self.nombre:
            raise ValueError(f"{self.type}: en_panne ({self.en_panne}) > nombre ({self.nombre})")
        return self

    @property
    def disponibles(self) -> int:
        return self.nombre - self.en_panne


class Flotte(Strict):
    types: list[TypeCamion] = P(unite="camions", source=SRC_MAIRIE, description="Flotte municipale par type.", min_length=1)
    taux_panne_journalier: float = P(
        unite="probabilité/camion/jour", source=SRC_MAIRIE, description="Pannes aléatoires en simulation.", ge=0, le=1
    )
    heures_service: float = P(unite="h/jour", source=SRC_MAIRIE, description="Durée de travail d'une tournée.", gt=0, le=24)
    vitesse_moyenne_kmh: float = P(
        unite="km/h", source=SRC_MAIRIE, description="Vitesse moyenne sur voie revêtue, hors pénalités.", gt=0
    )
    duree_service_point_min: float = P(
        unite="min", source=SRC_MAIRIE, description="Temps de chargement à un point de regroupement.", ge=0
    )
    duree_dechargement_min: float = P(
        unite="min", source=SRC_MAIRIE, description="Temps de vidage d'un camion à la décharge.", ge=0
    )
    location_capacite_t: float = P(
        unite="t/voyage", source=SRC_MAIRIE, description="Capacité d'un camion loué en cas de crise.", gt=0
    )
    location_cout_jour_fcfa: float = P(
        unite="FCFA/jour", source=SRC_MAIRIE,
        description="Coût journalier d'un camion loué avec chauffeur (carburant inclus).", ge=0,
    )
    depot: Site = P(unite="site", source=SRC_MAIRIE, description="Garage de départ et d'arrivée des camions.")
    decharges: list[Site] = P(
        unite="sites", source=SRC_MAIRIE, description="Sites de vidage (CTVD, centres de transit).", min_length=1
    )

    @property
    def disponibles(self) -> int:
        return sum(t.disponibles for t in self.types)


class Laabal(Strict):
    effectif: int = P(unite="agents", source=SRC_MAIRIE, description="Effectif de la brigade Laabal.", ge=0)
    capacite_m3_agent_jour: float = P(
        unite="m³/agent/jour", source=SRC_MAIRIE, description="Volume de dépotoir résorbé par agent et par jour.", ge=0
    )


class Budget(Strict):
    mensuel_fcfa: float = P(unite="FCFA/mois", source=SRC_MAIRIE, description="Budget de collecte (camions + points).", ge=0)


# --------------------------------------------------------------------------- contexte


class Reseau(Strict):
    saison: Saison = P(unite="-", source="Événement", description="Saison courante (change les pénalités du graphe).")
    penalite_non_revetu_pluies: float = P(
        unite="multiplicateur du temps de parcours", source=SRC_EQUIPE,
        description="Pénalité d'enlisement sur voies non revêtues en saison des pluies.", ge=1,
    )
    fermer_non_revetu_pluies: bool = P(
        unite="-", source=SRC_EQUIPE, description="Si vrai, les voies non revêtues sont fermées (et non pénalisées) en pluies."
    )
    troncons_fermes: list[int] = P(
        unite="identifiants de voie OSM", source="Événement", description="Tronçons fermés (retirés du graphe)."
    )


class QuartierAjoute(Strict):
    nom: str
    population: int = Field(..., gt=0)
    polygone: list[tuple[float, float]] = Field(..., min_length=3, description="Anneau [lon, lat] (fermé ou non).")


class Frequences(Strict):
    vidage_points_jours: float = P(
        unite="jours", source=SRC_MAIRIE, description="Intervalle cible entre deux vidages d'un point.", gt=0
    )


class Signalements(Strict):
    volume_m3: dict[Volume, float] = P(
        unite="m³", source=SRC_EQUIPE, description="Correspondance pictogramme de volume → m³ estimés."
    )
    types_autorises: list[TypeDepot] = P(unite="-", source=SRC_EQUIPE, description="Types de dépôt acceptés.")
    precision_gps_max_m: float = P(
        unite="m", source=SRC_EQUIPE, description="Au-delà, le signalement passe « à vérifier » (motif : GPS imprécis).", gt=0
    )
    tolerance_horloge_min: float = P(
        unite="min", source=SRC_EQUIPE, description="Avance tolérée de l'horloge du téléphone sur le serveur.", ge=0
    )
    anciennete_max_jours: float = P(
        unite="jours", source=SRC_EQUIPE, description="Un signalement plus ancien est rejeté (motif : trop ancien).", gt=0
    )
    doublon_distance_m: float = P(
        unite="m", source=SRC_EQUIPE, description="Rayon de détection d'un doublon probable (jamais fusionné sans Laabal).", gt=0
    )
    doublon_fenetre_jours: float = P(
        unite="jours", source=SRC_EQUIPE, description="Fenêtre temporelle de détection d'un doublon probable.", gt=0
    )
    vitesse_max_kmh: float = P(
        unite="km/h", source=SRC_EQUIPE, description="Au-delà entre deux signalements d'un même appareil : suspect.", gt=0
    )
    max_par_appareil_heure: int = P(
        unite="signalements/h", source=SRC_EQUIPE, description="Au-delà pour un même appareil : suspect (inondation).", ge=1
    )


class Optimisation(Strict):
    duree_max_s: float = P(unite="s", source=SRC_EQUIPE, description="Temps de calcul maximal par arrondissement.", ge=0)
    penalite_changement: float = P(
        unite="m équivalents", source=SRC_EQUIPE,
        description="Coût ajouté pour chaque point ou affectation modifié par rapport au plan précédent (stabilité).", ge=0,
    )
    paralleliser: bool = P(unite="-", source=SRC_EQUIPE, description="Résoudre les arrondissements en parallèle.")
    taille_maille_m: float = P(
        unite="m", source=SRC_EQUIPE, description="Côté des mailles de demande (agrégation du bâti / de la voirie).",
        ge=50, le=2000,
    )
    espacement_candidats_m: float = P(
        unite="m", source=SRC_EQUIPE, description="Espacement des emplacements candidats aux points de regroupement.",
        ge=50, le=3000,
    )
    facteur_detour_precollecte: float = P(
        unite="multiplicateur", source=SRC_EQUIPE,
        description="Distance réelle d'une charrette ≈ distance à vol d'oiseau × ce facteur.", ge=1,
    )
    penalite_non_servi_m: float = P(
        unite="m équivalents par m³", source=SRC_EQUIPE,
        description="Coût d'un m³/jour non servi (doit rester très supérieur aux distances réelles).", gt=0,
    )


class Simulation(Strict):
    duree_jours: int = P(unite="jours", source=SRC_EQUIPE, description="Horizon simulé.", ge=1)
    repetitions: int = P(unite="tirages", source=SRC_EQUIPE, description="Nombre de tirages pour les intervalles.", ge=1)
    volume_depotoir_m3: float = P(
        unite="m³", source=SRC_EQUIPE, description="Volume moyen d'un dépotoir sauvage (pour compter les dépotoirs actifs).",
        gt=0,
    )
    resorption_informelle_jour: float = P(
        unite="part du stock/jour", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Part des dépôts sauvages qui disparaît chaque jour hors Laabal (brûlage, récupération informelle, "
                    "ruissellement).", ge=0, le=1,
    )
    stock_sauvage_initial_m3: float = P(
        unite="m³", source=SRC_MAIRIE + " (à estimer avec les signalements vérifiés)",
        description="Volume déjà accumulé dans les dépotoirs sauvages au début de la simulation.", ge=0,
    )


class IA(Strict):
    active: bool = P(unite="-", source=SRC_EQUIPE, description="Interrupteur général : faux = replis déterministes partout.")
    prediction_depots: bool = P(unite="-", source=SRC_EQUIPE, description="8.1 — demande anticipée (LightGBM).")
    candidats_clustering: bool = P(unite="-", source=SRC_EQUIPE, description="8.2 — candidats HDBSCAN.")
    bandit_tournees: bool = P(unite="-", source=SRC_EQUIPE, description="8.3 — poids adaptatifs des tournées.")
    arbitrage_crise: bool = P(unite="-", source=SRC_EQUIPE, description="8.5 — arbitrage NSGA-II.")


# --------------------------------------------------------------------------- racine


class Parametres(Strict):
    meta: Meta
    zone: Zone
    population: Population
    dechets: Dechets
    abonnement: Abonnement
    precollecte: PreCollecte
    points_regroupement: PointsRegroupement
    flotte: Flotte
    laabal: Laabal
    budget: Budget
    frequences: Frequences
    reseau: Reseau
    quartiers_ajoutes: list[QuartierAjoute] = P(
        unite="quartiers", source="Événement", description="Quartiers ajoutés (polygone dessiné + population)."
    )
    signalements: Signalements
    optimisation: Optimisation
    simulation: Simulation
    ia: IA

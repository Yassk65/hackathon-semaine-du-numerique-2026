"""Modèle des paramètres (source de vérité : `params/base.yaml`).

Chaque champ déclare son unité, sa source et son statut par défaut (« provisoire » =
à confirmer avec la mairie). Les valeurs, elles, ne vivent QUE dans le YAML : aucun
champ n'a de valeur par défaut ici, un paramètre manquant est une erreur explicite.

Pour marquer un paramètre comme confirmé sans toucher au code, ajouter son chemin
(ex. `flotte.types`) dans `meta.confirmes` du YAML.
"""

from __future__ import annotations

from typing import Any, Literal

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


SRC_OPEN_BUILDINGS = "Google Open Buildings v3 (CC BY 4.0 / ODbL) — réglage de l'équipe"


class Demande(Strict):
    open_buildings: bool = P(
        unite="-", source=SRC_EQUIPE,
        description="Répartir la population selon le bâti Google Open Buildings (sinon : proxy de voirie OSM).",
    )
    confiance_min: float = P(
        unite="score 0–1", source=SRC_OPEN_BUILDINGS,
        description="Confiance minimale d'un bâtiment détecté pour être retenu (extraction et calcul).", ge=0, le=1,
    )
    aire_min_m2: float = P(
        unite="m²", source=SRC_OPEN_BUILDINGS,
        description="Bâtiments plus petits ignorés (abris, annexes, faux positifs).", ge=0,
    )
    aire_max_m2: float = P(
        unite="m²", source=SRC_OPEN_BUILDINGS,
        description="Plafond du poids d'un bâtiment : limite l'effet des grands bâtiments non résidentiels.", gt=0,
    )

    @model_validator(mode="after")
    def _bornes(self) -> Demande:
        if self.aire_min_m2 >= self.aire_max_m2:
            raise ValueError("demande.aire_min_m2 doit être inférieur à demande.aire_max_m2")
        return self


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
    baisse_vitesse_pluies: float = P(
        unite="part (0–0,9)", source=SRC_MAIRIE,
        description="Baisse de la vitesse sur TOUTES les voies en saison des pluies (chaussée mouillée, inondations).",
        ge=0, le=0.9,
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
    algorithme: Literal["graphes", "ortools"] = P(
        unite="-", source=SRC_EQUIPE,
        description="« graphes » : Dijkstra + p-médiane de Teitz-Bart + Clarke-Wright/2-opt/Or-opt (algorithmes "
                    "explicites) ; « ortools » : CP-SAT et OR-Tools Routing (comparaison).",
    )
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


class Periode(Strict):
    debut: int = Field(..., ge=1, description="Premier jour (1 = début de la simulation).")
    fin: int = Field(..., ge=1, description="Dernier jour inclus.")
    nom: str = ""


class SimMenages(Strict):
    ecart_socio_economique: float = P(
        unite="part", source=SRC_MAIRIE + " (enquête ménages à mener)",
        description="Écart de production entre quartiers aisés et modestes : production × (1 ± écart).", ge=0, le=0.9,
    )
    periodes_festives: list[Periode] = P(unite="jours", source=SRC_MAIRIE,
                                         description="Périodes de production accrue (fêtes).")
    facteur_festif: float = P(unite="multiplicateur", source=SRC_MAIRIE,
                              description="Production pendant une période festive.", ge=1)
    poids_regularite: float = P(
        unite="-", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Effet de la régularité observée du service (retards, débordements) sur l'envie de s'abonner.",
        ge=0, le=1,
    )
    incitation_communautaire: float = P(
        unite="-", source=SRC_EQUIPE + " — calibrable (IA 8.4)",
        description="Poids du taux d'abonnement du voisinage (même zone) dans la décision d'un ménage.", ge=0, le=1,
    )
    retard_tolere_jours: float = P(
        unite="jours", source=SRC_MAIRIE,
        description="Retard de pré-collecte au-delà duquel un abonné jette une part de ses déchets en dépôt sauvage.",
        ge=0,
    )
    part_sauvage_en_retard: float = P(
        unite="part/jour", source=SRC_MAIRIE,
        description="Part des déchets en attente jetée chaque jour par un abonné quand le retard dépasse la tolérance.",
        ge=0, le=1,
    )
    apport_volontaire_max: float = P(
        unite="part", source=SRC_MAIRIE,
        description="Part des déchets d'un non-abonné apportée au point de regroupement s'il est tout proche et "
                    "non saturé.", ge=0, le=1,
    )
    distance_apport_km: float = P(
        unite="km", source=SRC_MAIRIE,
        description="Distance caractéristique de l'apport volontaire (la part est divisée par e tous les X km).", gt=0,
    )
    effet_surveillance: float = P(
        unite="part", source=SRC_MAIRIE,
        description="Baisse du dépôt sauvage dans une zone où la brigade a déjà verbalisé des pièges ou vérifié "
                    "des dépotoirs (surveillance perçue).", ge=0, le=1,
    )


class VehiculePreCollecte(Strict):
    type: str
    part: float = Field(..., ge=0, le=1, description="Part des équipes équipées de ce véhicule.")
    capacite_m3: float = Field(..., gt=0)
    rotations_jour: float = Field(..., gt=0)


class SimPreCollecte(Strict):
    vehicules: list[VehiculePreCollecte] = P(unite="véhicules", source=SRC_MAIRIE,
                                             description="Parc des pré-collecteurs (charrettes, tricycles…).",
                                             min_length=1)
    detour_max_points: int = P(
        unite="points", source=SRC_EQUIPE,
        description="Points voisins essayés quand le point habituel est plein ou inaccessible.", ge=0,
    )
    perte_detour: float = P(
        unite="part", source=SRC_MAIRIE,
        description="Capacité de pré-collecte perdue pour chaque détour vers un autre point (temps, distance).",
        ge=0, le=1,
    )
    deversement_saturation: float = P(
        unite="part", source=SRC_MAIRIE,
        description="Part déversée en dépôt sauvage quand aucun point voisin n'a de place (le reste attend).",
        ge=0, le=1,
    )


class SimPoints(Strict):
    seuil_alerte: float = P(unite="part de capacité", source=SRC_MAIRIE,
                            description="Remplissage déclenchant l'alerte de saturation.", gt=0, le=1)
    taux_hors_service_jour: float = P(
        unite="probabilité/jour", source=SRC_MAIRIE,
        description="Probabilité qu'un point soit hors service un jour donné (dégradation, conflit de voisinage).",
        ge=0, le=1,
    )


class SimSignalements(Strict):
    probabilite_jour: float = P(
        unite="probabilité/jour", source=SRC_MAIRIE + " (à mesurer avec la PWA)",
        description="Chance qu'un dépotoir encore non signalé le soit dans la journée.", ge=0, le=1,
    )
    parts_sources: dict[str, float] = P(unite="part", source=SRC_MAIRIE,
                                        description="Origine des signalements (citoyen, agent, capteur).")
    fiabilite_sources: dict[str, float] = P(unite="part", source=SRC_MAIRIE,
                                            description="Indice de confiance de chaque source (0 à 1).")
    taux_fausses_alertes: float = P(
        unite="par signalement réel", source=SRC_MAIRIE,
        description="Fausses alertes (dépôt inexistant ou déjà traité) par signalement réel.", ge=0,
    )
    taux_pieges: float = P(unite="par signalement réel", source=SRC_MAIRIE,
                           description="Signalements piégés ou malveillants par signalement réel.", ge=0)
    taux_doublons: float = P(unite="par signalement réel", source=SRC_MAIRIE,
                             description="Signalements en double d'un même dépotoir.", ge=0)
    detection_doublons: float = P(
        unite="part", source="Circuit d'ingestion (contrôles automatiques)",
        description="Part des doublons écartés automatiquement (distance et fenêtre de temps).", ge=0, le=1,
    )
    rejet_coordonnees: float = P(
        unite="part", source="Circuit d'ingestion (contrôles automatiques)",
        description="Part des fausses alertes écartées sans visite (coordonnées hors zone, incohérentes).",
        ge=0, le=1,
    )
    rayon_sensible_m: float = P(unite="m", source=SRC_EQUIPE,
                                description="Un dépotoir à moins de ce rayon d'une école, d'un marché ou d'un "
                                            "centre de santé (OSM) est prioritaire.", gt=0)
    part_sensible_sans_osm: float = P(unite="part", source=SRC_EQUIPE,
                                      description="Part des dépotoirs supposés sensibles si les lieux OSM manquent.",
                                      ge=0, le=1)


class SimBrigade(Strict):
    part_verification: float = P(unite="part de l'effectif", source=SRC_MAIRIE,
                                 description="Agents affectés aux vérifications sur le terrain.", ge=0, le=1)
    verifications_agent_jour: float = P(unite="visites/agent/jour", source=SRC_MAIRIE,
                                        description="Visites de vérification par agent et par jour.", ge=0)
    erreur_estimation_volume: float = P(unite="part", source=SRC_MAIRIE,
                                        description="Erreur relative de l'estimation du volume sur place.", ge=0, le=1)
    seuil_camion_m3: float = P(unite="m³", source=SRC_MAIRIE,
                               description="Au-delà, un dépotoir vérifié demande un camion ; en deçà, la brigade "
                                           "l'enlève à la main.", gt=0)
    cout_verification_fcfa: float = P(unite="FCFA/visite", source=SRC_MAIRIE,
                                      description="Coût d'une visite de vérification (déplacement, vacation).", ge=0)
    cout_m3_nettoye_fcfa: float = P(unite="FCFA/m³", source=SRC_MAIRIE,
                                    description="Coût du nettoyage manuel par la brigade.", ge=0)
    delai_critique_jours: float = P(
        unite="jours", source=SRC_MAIRIE,
        description="Au-delà de ce délai après validation, un dépotoir non enlevé attire d'autres dépôts.", ge=0,
    )
    proliferation_jour: float = P(unite="part/jour", source=SRC_MAIRIE,
                                  description="Croissance quotidienne d'un dépotoir validé au-delà du délai critique.",
                                  ge=0, le=1)


class SimMairie(Strict):
    maintenance_preventive_jours: int = P(
        unite="jours", source=SRC_MAIRIE,
        description="Chaque camion est immobilisé 1 jour tous les N jours pour maintenance préventive (0 = aucune).",
        ge=0,
    )
    duree_panne_jours: tuple[int, int] = P(unite="jours", source=SRC_MAIRIE,
                                           description="Durée d'une panne : tirée entre ces deux bornes.")
    cout_reparation_fcfa: float = P(unite="FCFA/panne", source=SRC_MAIRIE,
                                    description="Coût moyen d'une réparation (maintenance curative).", ge=0)
    cout_traitement_t_fcfa: float = P(unite="FCFA/t", source=SRC_MAIRIE,
                                      description="Coût de traitement ou d'enfouissement au site final.", ge=0)
    voyages_max_jour: float = P(unite="voyages/camion/jour", source=SRC_MAIRIE,
                                description="Voyages qu'un camion peut faire dans sa journée (capacité libre).", gt=0)
    distance_voyage_km: float = P(unite="km", source=SRC_MAIRIE,
                                  description="Distance moyenne d'un voyage hors tournée (dépotoir, passage en plus).",
                                  gt=0)
    seuil_alerte_budget: float = P(
        unite="part", source=SRC_MAIRIE,
        description="Dépenses cumulées / budget au prorata au-delà desquelles la mairie passe en mode économie.",
        gt=0,
    )
    delai_implantation_point_jours: int = P(
        unite="jours", source=SRC_MAIRIE,
        description="Délai entre l'apparition d'un nouveau quartier et l'ouverture du point de regroupement proposé.",
        ge=0,
    )
    frequence_dynamique: bool = P(unite="-", source=SRC_EQUIPE,
                                  description="Passages en plus sur les points en alerte et les dépotoirs validés.")
    seuil_reoptimisation_satures: int = P(
        unite="points", source=SRC_EQUIPE,
        description="Nombre de points saturés qui déclenche une réoptimisation (pic de saturation).", ge=1,
    )


class SimPluies(Strict):
    baisse_capacite_camions: float = P(unite="part", source=SRC_MAIRIE,
                                       description="Capacité de collecte perdue (vitesse réduite, enlisement).",
                                       ge=0, le=1)
    part_points_inaccessibles: float = P(
        unite="part", source=SRC_MAIRIE + " (à croiser avec la carte des bas-fonds)",
        description="Points en bas-fond ou sur piste non revêtue inaccessibles aux camions par temps de pluie.",
        ge=0, le=1,
    )
    ruissellement_jour: float = P(unite="part du stock/jour", source=SRC_MAIRIE,
                                  description="Part des dépôts sauvages entraînée vers les caniveaux par jour de pluie.",
                                  ge=0, le=1)


class EvenementSim(Strict):
    type: Literal["pluies", "panne", "nouveau_quartier", "pic_signalements", "depotoir"]
    jour: int = Field(..., ge=1)
    fin: int | None = Field(None, ge=1, description="pluies, pic : dernier jour inclus.")
    camions: int | None = Field(None, ge=1, description="panne : nombre de camions immobilisés.")
    duree_jours: int | None = Field(None, ge=1, description="panne : durée d'immobilisation.")
    nom: str | None = None
    population: int | None = Field(None, gt=0, description="nouveau quartier : population initiale.")
    polygone: list[tuple[float, float]] | None = Field(None, min_length=3, description="nouveau quartier : [lon, lat].")
    equipement_routier: float | None = Field(None, ge=0, le=1, description="nouveau quartier : desserte (0 à 1).")
    avec_point: bool | None = Field(None, description="nouveau quartier : point de regroupement déjà installé.")
    facteur: float | None = Field(None, gt=0, description="pic : multiplicateur des signalements.")
    secteur: str | None = Field(None, description="pluies : zone touchée (nom de zone du plan) ; absent = toute la ville.")
    facteur_vitesse: float | None = Field(None, gt=0, le=1, description="pluies : vitesse des camions (1 = normale).")
    camions_ids: list[str] | None = Field(None, description="panne : identifiants précis (ex. benne_tasseuse-03).")
    lon: float | None = Field(None, ge=-180, le=180, description="depotoir : position signalée.")
    lat: float | None = Field(None, ge=-90, le=90, description="depotoir : position signalée.")
    volume_m3: float | None = Field(None, gt=0, le=10000, description="depotoir : volume signalé.")

    @model_validator(mode="after")
    def _complet(self) -> EvenementSim:
        manque = {"pluies": ["fin"], "panne": ["duree_jours"], "pic_signalements": ["fin", "facteur"],
                  "nouveau_quartier": ["population", "polygone"], "depotoir": ["lon", "lat", "volume_m3"]}[self.type]
        if self.type == "panne" and not self.camions and not self.camions_ids:
            raise ValueError("événement panne : camions ou camions_ids obligatoire")
        absents = [c for c in manque if getattr(self, c) is None]
        if absents:
            raise ValueError(f"événement {self.type} : {', '.join(absents)} obligatoire(s)")
        if self.fin is not None and self.fin < self.jour:
            raise ValueError("événement : fin avant le début")
        return self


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
    menages: SimMenages = P(unite="-", source=SRC_MAIRIE, description="Production et comportements des ménages.")
    precollecte: SimPreCollecte = P(unite="-", source=SRC_MAIRIE, description="Véhicules et règles des pré-collecteurs.")
    points: SimPoints = P(unite="-", source=SRC_MAIRIE, description="États des points de regroupement.")
    signalements: SimSignalements = P(unite="-", source=SRC_MAIRIE,
                                      description="Signalements de dépotoirs : sources, fausses alertes, pièges.")
    brigade: SimBrigade = P(unite="-", source=SRC_MAIRIE, description="Vérification et nettoyage par la brigade Laabal.")
    mairie: SimMairie = P(unite="-", source=SRC_MAIRIE, description="Flotte, maintenance, budget, fréquences, traitement.")
    pluies: SimPluies = P(unite="-", source=SRC_MAIRIE, description="Effets de la saison des pluies sur la collecte.")
    evenements: list[EvenementSim] = P(
        unite="événements", source="Scénario",
        description="Événements datés injectés pendant la simulation (pluies, pannes, nouveau quartier, pic).",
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
    demande: Demande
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

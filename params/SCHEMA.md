# Paramètres — documentation générée

> Fichier généré par `python -m app.params.docs` à partir de `backend/app/params/models.py`
> et des valeurs de `params/base.yaml`. Ne pas éditer à la main.
>
> **Statut `provisoire` = à confirmer avec la mairie.** Pour confirmer un paramètre, ajouter
> son chemin dans `meta.confirmes` de `base.yaml`.


## `meta`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `meta.nom` | Référence Ouagadougou (hypothèses de départ) | - | provisoire | Choix de l'équipe (réglage technique) | Nom lisible du jeu de paramètres. |
| `meta.version` | 1 | - | provisoire | Choix de l'équipe (réglage technique) | Version du fichier, à incrémenter. |
| `meta.graine` | 42 | - | provisoire | Choix de l'équipe (réglage technique) | Graine aléatoire : même graine = mêmes événements simulés (comparaisons équit… |
| `meta.confirmes` | [] | chemins | provisoire | Mairie | Chemins des paramètres confirmés avec la mairie (ex. `flotte.types`). |

## `zone`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `zone.ville` | Ouagadougou | - | provisoire | Choix de l'équipe (réglage technique) | Commune étudiée. |
| `zone.bbox` | [-1.66, 12.245, -1.4, 12.495] | degrés WGS84 [ouest, sud, est, nord] | provisoire | Emprise approximative de la commune — remplacée par les limites OSM dès qu'el… | Périmètre : tout signalement hors de cette emprise est rejeté. |
| `zone.crs_metrique` | EPSG:32630 | code EPSG | provisoire | Choix de l'équipe (réglage technique) | Projection métrique pour les distances (UTM 30N couvre Ouagadougou). |
| `zone.arrondissement_defaut` | Baskuy | - | provisoire | Choix de l'équipe (réglage technique) | Arrondissement du plan détaillé imprimable. |

## `population`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `population.total` | 2700000 | habitants | provisoire | Hypothèse de départ — à confirmer avec la mairie (ordre de grandeur RGPH 2019… | Population totale utilisée pour caler la demande estimée à partir du bâti. |
| `population.taille_menage` | 5.0 | personnes/ménage | provisoire | Hypothèse de départ — à confirmer avec la mairie | Taille moyenne d'un ménage. |

## `demande`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `demande.open_buildings` | true | - | provisoire | Choix de l'équipe (réglage technique) | Répartir la population selon le bâti Google Open Buildings (sinon : proxy de … |
| `demande.confiance_min` | 0.7 | score 0–1 | provisoire | Google Open Buildings v3 (CC BY 4.0 / ODbL) — réglage de l'équipe | Confiance minimale d'un bâtiment détecté pour être retenu (extraction et calc… |
| `demande.aire_min_m2` | 12.0 | m² | provisoire | Google Open Buildings v3 (CC BY 4.0 / ODbL) — réglage de l'équipe | Bâtiments plus petits ignorés (abris, annexes, faux positifs). |
| `demande.aire_max_m2` | 600.0 | m² | provisoire | Google Open Buildings v3 (CC BY 4.0 / ODbL) — réglage de l'équipe | Plafond du poids d'un bâtiment : limite l'effet des grands bâtiments non rési… |

## `dechets`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `dechets.production_kg_hab_jour` | 0.6 | kg/hab/jour | provisoire | Hypothèse de départ — à confirmer avec la mairie | Production moyenne de déchets ménagers. |
| `dechets.densite_kg_m3` | 400.0 | kg/m³ | provisoire | Hypothèse de départ — à confirmer avec la mairie | Densité des déchets non compactés (conversion masse ↔ volume). |
| `dechets.facteur_saison_pluies` | 1.15 | multiplicateur | provisoire | Hypothèse de départ — à confirmer avec la mairie | Hausse de production/volume en saison des pluies. |

## `abonnement`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `abonnement.taux_initial` | 0.4 | part des ménages | provisoire | Hypothèse de départ — à confirmer avec la mairie | Part des ménages abonnés à la pré-collecte au départ. |
| `abonnement.prix_mensuel_fcfa` | 1500.0 | FCFA/ménage/mois | provisoire | Hypothèse de départ — à confirmer avec la mairie | Prix de l'abonnement. |
| `abonnement.sensibilite_prix` | 0.15 | par 1000 FCFA | provisoire | Choix de l'équipe (réglage technique) — calibrable (IA 8.4) | Baisse relative de la probabilité de s'abonner par tranche de 1000 FCFA. |
| `abonnement.sensibilite_distance` | 0.3 | par km | provisoire | Choix de l'équipe (réglage technique) — calibrable (IA 8.4) | Baisse relative de la probabilité de s'abonner par km jusqu'au point de regro… |
| `abonnement.prix_reference_fcfa` | 1500.0 | FCFA/ménage/mois | provisoire | Hypothèse de départ — à confirmer avec la mairie | Prix auquel correspond `taux_initial` (référence de l'effet prix en simulation). |
| `abonnement.vitesse_adoption` | 0.03 | part/jour | provisoire | Choix de l'équipe (réglage technique) — calibrable (IA 8.4) | Part de l'écart au taux d'abonnement « désiré » comblée chaque jour (simulati… |
| `abonnement.propension_depot_sauvage` | 0.35 | part | provisoire | Choix de l'équipe (réglage technique) — calibrable (IA 8.4) | Part des déchets non collectés d'un ménage qui finit en dépotoir sauvage. |

## `precollecte`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `precollecte.nb_precollecteurs` | 1200 | équipes | provisoire | Hypothèse de départ — à confirmer avec la mairie | Nombre d'équipes de pré-collecte. |
| `precollecte.capacite_m3` | 1.0 | m³/rotation | provisoire | Hypothèse de départ — à confirmer avec la mairie | Capacité d'une charrette ou d'un tricycle. |
| `precollecte.rotations_jour` | 3 | rotations/jour | provisoire | Hypothèse de départ — à confirmer avec la mairie | Rotations par équipe et par jour. |
| `precollecte.distance_max_km` | 1.5 | km | provisoire | Hypothèse de départ — à confirmer avec la mairie | Distance maximale ménage → point de regroupement pour une charrette. |
| `precollecte.seuil_rentabilite_abonnes` | 80 | abonnés/équipe | provisoire | Choix de l'équipe (réglage technique) — calibrable (IA 8.4) | En dessous, une équipe de pré-collecte cesse son activité. |

## `points_regroupement`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `points_regroupement.nb_max` | 150 | points | provisoire | Hypothèse de départ — à confirmer avec la mairie | Nombre maximal de points de regroupement (K). |
| `points_regroupement.capacite_m3` | 30.0 | m³ | provisoire | Hypothèse de départ — à confirmer avec la mairie | Capacité de stockage d'un point. |
| `points_regroupement.cout_installation_fcfa` | 2000000.0 | FCFA | provisoire | Hypothèse de départ — à confirmer avec la mairie | Coût d'aménagement d'un point. |
| `points_regroupement.existants` | [] | sites | provisoire | Mairie / terrain | Points déjà en service (gardés en priorité pour la stabilité). |

## `flotte`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `flotte.types` | [{"type": "benne_tasseuse", "nombre": 20, "en_panne": 0, "capacite_t": 8.0, "… | camions | provisoire | Hypothèse de départ — à confirmer avec la mairie | Flotte municipale par type. |
| `flotte.taux_panne_journalier` | 0.03 | probabilité/camion/jour | provisoire | Hypothèse de départ — à confirmer avec la mairie | Pannes aléatoires en simulation. |
| `flotte.heures_service` | 8.0 | h/jour | provisoire | Hypothèse de départ — à confirmer avec la mairie | Durée de travail d'une tournée. |
| `flotte.vitesse_moyenne_kmh` | 20.0 | km/h | provisoire | Hypothèse de départ — à confirmer avec la mairie | Vitesse moyenne sur voie revêtue, hors pénalités. |
| `flotte.duree_service_point_min` | 15.0 | min | provisoire | Hypothèse de départ — à confirmer avec la mairie | Temps de chargement à un point de regroupement. |
| `flotte.duree_dechargement_min` | 20.0 | min | provisoire | Hypothèse de départ — à confirmer avec la mairie | Temps de vidage d'un camion à la décharge. |
| `flotte.location_capacite_t` | 8.0 | t/voyage | provisoire | Hypothèse de départ — à confirmer avec la mairie | Capacité d'un camion loué en cas de crise. |
| `flotte.location_cout_jour_fcfa` | 180000.0 | FCFA/jour | provisoire | Hypothèse de départ — à confirmer avec la mairie | Coût journalier d'un camion loué avec chauffeur (carburant inclus). |
| `flotte.depot` | {"nom": "Garage municipal (position provisoire)", "lon": -1.52, "lat": 12.37,… | site | provisoire | Hypothèse de départ — à confirmer avec la mairie | Garage de départ et d'arrivée des camions. |
| `flotte.decharges` | [{"nom": "CTVD de Polesgo (position approximative)", "lon": -1.45, "lat": 12.… | sites | provisoire | Hypothèse de départ — à confirmer avec la mairie | Sites de vidage (CTVD, centres de transit). |

## `laabal`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `laabal.effectif` | 1000 | agents | provisoire | Hypothèse de départ — à confirmer avec la mairie | Effectif de la brigade Laabal. |
| `laabal.capacite_m3_agent_jour` | 0.5 | m³/agent/jour | provisoire | Hypothèse de départ — à confirmer avec la mairie | Volume de dépotoir résorbé par agent et par jour. |

## `budget`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `budget.mensuel_fcfa` | 450000000.0 | FCFA/mois | provisoire | Hypothèse de départ — à confirmer avec la mairie | Budget de collecte (camions + points). |

## `frequences`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `frequences.vidage_points_jours` | 2.0 | jours | provisoire | Hypothèse de départ — à confirmer avec la mairie | Intervalle cible entre deux vidages d'un point. |

## `reseau`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `reseau.saison` | seche | - | provisoire | Événement | Saison courante (change les pénalités du graphe). |
| `reseau.penalite_non_revetu_pluies` | 3.0 | multiplicateur du temps de parcours | provisoire | Choix de l'équipe (réglage technique) | Pénalité d'enlisement sur voies non revêtues en saison des pluies. |
| `reseau.fermer_non_revetu_pluies` | false | - | provisoire | Choix de l'équipe (réglage technique) | Si vrai, les voies non revêtues sont fermées (et non pénalisées) en pluies. |
| `reseau.baisse_vitesse_pluies` | 0.2 | part (0–0,9) | provisoire | Hypothèse de départ — à confirmer avec la mairie | Baisse de la vitesse sur TOUTES les voies en saison des pluies (chaussée moui… |
| `reseau.troncons_fermes` | [] | identifiants de voie OSM | provisoire | Événement | Tronçons fermés (retirés du graphe). |

## `quartiers_ajoutes`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `quartiers_ajoutes` | [] | quartiers | provisoire | Événement | Quartiers ajoutés (polygone dessiné + population). |

## `signalements`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `signalements.volume_m3` | {"sac": 0.05, "brouette": 0.3, "charrette": 1.0, "camion": 6.0} | m³ | provisoire | Choix de l'équipe (réglage technique) | Correspondance pictogramme de volume → m³ estimés. |
| `signalements.types_autorises` | ["menager", "plastiques", "gravats", "vegetaux", "mixte", "autre"] | - | provisoire | Choix de l'équipe (réglage technique) | Types de dépôt acceptés. |
| `signalements.precision_gps_max_m` | 50.0 | m | provisoire | Choix de l'équipe (réglage technique) | Au-delà, le signalement passe « à vérifier » (motif : GPS imprécis). |
| `signalements.tolerance_horloge_min` | 10.0 | min | provisoire | Choix de l'équipe (réglage technique) | Avance tolérée de l'horloge du téléphone sur le serveur. |
| `signalements.anciennete_max_jours` | 60.0 | jours | provisoire | Choix de l'équipe (réglage technique) | Un signalement plus ancien est rejeté (motif : trop ancien). |
| `signalements.doublon_distance_m` | 30.0 | m | provisoire | Choix de l'équipe (réglage technique) | Rayon de détection d'un doublon probable (jamais fusionné sans Laabal). |
| `signalements.doublon_fenetre_jours` | 7.0 | jours | provisoire | Choix de l'équipe (réglage technique) | Fenêtre temporelle de détection d'un doublon probable. |
| `signalements.vitesse_max_kmh` | 120.0 | km/h | provisoire | Choix de l'équipe (réglage technique) | Au-delà entre deux signalements d'un même appareil : suspect. |
| `signalements.max_par_appareil_heure` | 20 | signalements/h | provisoire | Choix de l'équipe (réglage technique) | Au-delà pour un même appareil : suspect (inondation). |

## `optimisation`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `optimisation.algorithme` | graphes | - | provisoire | Choix de l'équipe (réglage technique) | « graphes » : Dijkstra + p-médiane de Teitz-Bart + Clarke-Wright/2-opt/Or-opt… |
| `optimisation.duree_max_s` | 15.0 | s | provisoire | Choix de l'équipe (réglage technique) | Temps de calcul maximal par arrondissement. |
| `optimisation.penalite_changement` | 500.0 | m équivalents | provisoire | Choix de l'équipe (réglage technique) | Coût ajouté pour chaque point ou affectation modifié par rapport au plan préc… |
| `optimisation.paralleliser` | true | - | provisoire | Choix de l'équipe (réglage technique) | Résoudre les arrondissements en parallèle. |
| `optimisation.taille_maille_m` | 300.0 | m | provisoire | Choix de l'équipe (réglage technique) | Côté des mailles de demande (agrégation du bâti / de la voirie). |
| `optimisation.espacement_candidats_m` | 400.0 | m | provisoire | Choix de l'équipe (réglage technique) | Espacement des emplacements candidats aux points de regroupement. |
| `optimisation.facteur_detour_precollecte` | 1.3 | multiplicateur | provisoire | Choix de l'équipe (réglage technique) | Distance réelle d'une charrette ≈ distance à vol d'oiseau × ce facteur. |
| `optimisation.penalite_non_servi_m` | 50000.0 | m équivalents par m³ | provisoire | Choix de l'équipe (réglage technique) | Coût d'un m³/jour non servi (doit rester très supérieur aux distances réelles). |

## `simulation`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `simulation.duree_jours` | 90 | jours | provisoire | Choix de l'équipe (réglage technique) | Horizon simulé. |
| `simulation.repetitions` | 5 | tirages | provisoire | Choix de l'équipe (réglage technique) | Nombre de tirages pour les intervalles. |
| `simulation.volume_depotoir_m3` | 5.0 | m³ | provisoire | Choix de l'équipe (réglage technique) | Volume moyen d'un dépotoir sauvage (pour compter les dépotoirs actifs). |
| `simulation.resorption_informelle_jour` | 0.01 | part du stock/jour | provisoire | Choix de l'équipe (réglage technique) — calibrable (IA 8.4) | Part des dépôts sauvages qui disparaît chaque jour hors Laabal (brûlage, récu… |
| `simulation.stock_sauvage_initial_m3` | 40000.0 | m³ | provisoire | Hypothèse de départ — à confirmer avec la mairie (à estimer avec les signalem… | Volume déjà accumulé dans les dépotoirs sauvages au début de la simulation. |
| `simulation.menages` | {"ecart_socio_economique": 0.25, "periodes_festives": [{"debut": 28, "fin": 3… | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | Production et comportements des ménages. |
| `simulation.precollecte` | {"vehicules": [{"type": "charrette", "part": 0.5, "capacite_m3": 0.8, "rotati… | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | Véhicules et règles des pré-collecteurs. |
| `simulation.points` | {"seuil_alerte": 0.8, "taux_hors_service_jour": 0.002} | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | États des points de regroupement. |
| `simulation.signalements` | {"probabilite_jour": 0.1, "parts_sources": {"citoyen": 0.7, "agent": 0.25, "c… | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | Signalements de dépotoirs : sources, fausses alertes, pièges. |
| `simulation.brigade` | {"part_verification": 0.1, "verifications_agent_jour": 4.0, "erreur_estimatio… | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | Vérification et nettoyage par la brigade Laabal. |
| `simulation.mairie` | {"maintenance_preventive_jours": 30, "duree_panne_jours": [1, 4], "cout_repar… | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | Flotte, maintenance, budget, fréquences, traitement. |
| `simulation.pluies` | {"baisse_capacite_camions": 0.25, "part_points_inaccessibles": 0.15, "ruissel… | - | provisoire | Hypothèse de départ — à confirmer avec la mairie | Effets de la saison des pluies sur la collecte. |
| `simulation.evenements` | [] | événements | provisoire | Scénario | Événements datés injectés pendant la simulation (pluies, pannes, nouveau quar… |

## `ia`

| Paramètre | Valeur | Unité | Statut | Source | Description |
|---|---|---|---|---|---|
| `ia.active` | true | - | provisoire | Choix de l'équipe (réglage technique) | Interrupteur général : faux = replis déterministes partout. |
| `ia.prediction_depots` | true | - | provisoire | Choix de l'équipe (réglage technique) | 8.1 — demande anticipée (LightGBM). |
| `ia.candidats_clustering` | true | - | provisoire | Choix de l'équipe (réglage technique) | 8.2 — candidats HDBSCAN. |
| `ia.bandit_tournees` | false | - | provisoire | Choix de l'équipe (réglage technique) | 8.3 — poids adaptatifs des tournées. |
| `ia.arbitrage_crise` | true | - | provisoire | Choix de l'équipe (réglage technique) | 8.5 — arbitrage NSGA-II. |

## Scénarios

Surcharges dans `params/scenarios/` (fusion récursive, listes remplacées, héritage via `herite: [...]`).

- `budget_reduit`
- `crise_jury`
- `hausse_abonnements`
- `nouveau_quartier`
- `panne_camions`
- `reference`
- `saison_pluies`

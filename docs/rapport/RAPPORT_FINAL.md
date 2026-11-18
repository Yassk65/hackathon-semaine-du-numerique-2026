# Assainissement de Ouaga — rapport final

**Outil libre d'aide à la décision pour la gestion des déchets de Ouagadougou : du signalement des dépotoirs sauvages à la planification de leur collecte.**

Hackathon Semaine du numérique 2026 · rapport généré le 18 novembre 2026 · code sous licence MIT, données proposées sous ODbL 1.0.

> **Lire ce rapport.** Chaque chiffre provient d'une exécution réelle de l'outil sur ce poste le 18/11/2026 (commandes indiquées). Trois natures de données sont distinguées partout : **terrain** (observé), **estimée** (calculée par le modèle) et **synthétique** (fictive, pour la démonstration). Les paramètres de départ (flotte, budget, production par habitant…) sont **provisoires, à confirmer avec la mairie**.

## 1. Résumé

| | |
|---|---|
| **Problème** | Une partie des déchets de Ouagadougou finit en dépôts sauvages, souvent au bord des caniveaux. La collecte repose sur des acteurs multiples (ménages, pré-collecteurs, mairie, brigade Laabal) et sur un site de traitement unique, le CTVD de Polesgo. |
| **Réponse** | Une chaîne complète **CAPTURER → SYNCHRONISER → VÉRIFIER → PLANIFIER → SIMULER → DÉCIDER** : application de signalement hors connexion avec floutage sur le téléphone, file de vérification Laabal, plan de collecte (points de regroupement et tournées) recalculé en direct, simulation multi-acteurs sur 90 jours, jeu de données ouvert. |
| **Données** | Réseau routier OpenStreetMap (≈ 84 000 nœuds) ; **1 707 512 bâtiments Google Open Buildings** dans l'emprise de la commune (confiance ≥ 0,70), dont **1 318 798** retenus pour répartir la population. |
| **Plan de référence** | 150 points de regroupement, **≈ 610 t/jour** collectées sur 1 620 t produites, 26 camions sur 30, 2 671 km/jour, 6 312 FCFA/t, **20 à 23 s** de calcul pour toute la ville. |
| **Épreuve du jury** | Répétition automatique : **11/11 étapes réussies en 74 s** — 40/40 pièges traités comme attendu ; crise (5 bennes en panne + pluies + voie revêtue fermée + quartier de 30 000 habitants) recalculée en **18,4 s** avec contrôles verts. |
| **Livrables** | PWA terrain, plateforme et tableau de bord, jeu GeoJSON ouvert (7 fichiers + `datapackage.json`), vidéo de 3 min (`livrables/demo-3min.mp4`), ce rapport. |

## 2. Contexte

**Filière.** Les ménages abonnés remettent leurs déchets à des **pré-collecteurs** (charrettes, tricycles, camionnettes) qui les déposent dans des **centres de collecte / points de regroupement**. Des camions de la mairie ou de prestataires les transportent ensuite au **CTVD de Polesgo**, unique site de traitement de la ville, à l'extrême nord et souvent difficile d'accès en saison des pluies. Les taux d'abonnement ont toujours été bas (de l'ordre de 15 % des ménages dans un secteur étudié en 2010) : les non-abonnés brûlent, enfouissent ou déposent leurs déchets dans la nature.

**Brigade Laabal.** Unité civique placée sous l'autorité du ministère de la Sécurité, créée par décret le 18 juin 2025 et opérationnelle depuis le 7 août 2025 (« laabal » : droiture, probité en fulfuldé). Elle sensibilise d'abord, sanctionne en cas de refus ou de récidive, et impose des travaux d'intérêt communautaire (curage de caniveaux). Dans l'outil, elle **vérifie les signalements sur le terrain** et décide de leur sort ; dans la simulation, elle priorise les alertes, vérifie et nettoie les petits dépôts.

**Contrainte du défi.** Le jury injecte des signalements piégés et change les paramètres (panne de camions, saison des pluies, nouveau quartier) : le plan doit se recalculer et rester **cohérent**.

## 3. Architecture

| Brique | Technologie | Rôle |
|---|---|---|
| PWA terrain (`pwa/`) | React + TypeScript, Workbox, Dexie (IndexedDB), MediaPipe ; backend FastAPI + SQLite | Signaler hors connexion, flouter sur le téléphone, synchroniser sans doublon, afficher la décision Laabal |
| Pont (`ingest/pont_pwa.py`) | HTTP avec clé partagée, toutes les 10 s | Rapatrier les signalements et photos ; renvoyer statuts et décisions |
| Plateforme (`backend/`) | Python 3.13, FastAPI, Pydantic v2, SQLite WAL | Ingestion et contrôles, file Laabal, plan, simulation, IA, exports |
| Planificateur (`plan/`) | osmnx + scipy (graphe local), OR-Tools (placement, tournées) | Demande, candidats, points, tournées, contrôles de cohérence |
| Simulation (`sim/`) | NumPy vectorisé, graine fixe | 90 jours × 5 tirages en ≈ 3 s, KPI avec P10–P90 |
| Tableau de bord (`apps/dashboard/`) | React + MapLibre GL | Carte, file Laabal, tournées, événements en direct, simulation, plans imprimables |
| Paramètres (`params/`) | YAML unique + scénarios en surcharge, schéma généré | Source de vérité documentée (unité, source, statut) |

Tout fonctionne **sans service distant** : graphe routier en cache, modèles de floutage préchargés, fond de carte hors ligne de secours. Une seule commande lance la démonstration (`.\demo.ps1`).

![Tournées de collecte recalculées en direct (5 camions en panne, pluies, quartier ajouté en orange)](figures/controles-crise.png)

## 4. Données et licences

| Donnée | Source | Usage | Nature | Licence |
|---|---|---|---|---|
| Réseau routier, contour de la commune, lieux (écoles, santé, marchés) | OpenStreetMap, extraction du 18/11/2026 | Graphe de calcul, périmètre, lieux sensibles | terrain | ODbL |
| Bâtiments | **Google Open Buildings v3**, variante « points », tuile S2 `0e3` | Répartition de la population | terrain → estimée | CC BY 4.0 ou ODbL |
| Population totale | Ordre de grandeur RGPH 2019 projeté (2,7 M hab.) | Calage de la demande | estimée, provisoire | — |
| Signalements de démonstration | Générateur `app.synth` (graine fixe) | Démo, pièges | **synthétique** | — |
| Paramètres (flotte, budget, coûts, comportements) | `params/base.yaml` | Plan et simulation | provisoire | — |

**Intégration d'Open Buildings.** Le script `data/prepare/fetch_open_buildings.py` télécharge (de façon reprenable) la variante « points » de la tuile couvrant Ouagadougou : **366 Mo au lieu de 1 348 Mo** pour la variante polygones, avec exactement les colonnes utiles (centroïde, surface, confiance). Sur 14 203 444 bâtiments de la tuile, **1 707 512** tombent dans l'emprise de la commune avec une confiance ≥ 0,70 (surface bâtie : 82,8 km², surface médiane : 29,4 m²). Le planificateur retient ceux d'au moins 12 m² situés dans le contour OSM de la commune (**1 318 798**) et plafonne le poids de chaque bâtiment à 600 m² pour ne pas surestimer la population des grands bâtiments non résidentiels (marchés, entrepôts). La population provisoire est répartie au prorata de cette surface sur des mailles de 300 m (5 553 mailles).

**Effet sur le plan de référence** (même population totale, mêmes paramètres) :

| Indicateur | Proxy voirie OSM (avant) | Bâti Open Buildings (après) |
|---|---:|---:|
| Population de la zone centrale (Baskuy) | 313 425 | **484 217** (+54 %) |
| Points de regroupement à Baskuy | 18 | **27** |
| Population de la zone synthétique 06 | 313 547 | 450 984 (+44 %) |
| Population des zones périphériques (01, 04, 09, 12) | 431 369 | 298 527 (−31 %) |
| Collecte planifiée | 613,0 t/j | 608,7 t/j |
| Kilomètres par jour | 2 830 | 2 671 (−5,6 %) |
| Coût par tonne | 6 626 FCFA | 6 312 FCFA |
| Besoins non servis listés | 12 | 16 |

La voirie surestimait les quartiers périphériques, où les rues sont tracées mais peu bâties ; le bâti réel concentre la population au centre, où le plan place désormais davantage de points. Le temps de calcul est maîtrisé : l'agrégation par maille est mise en cache (0,3 s par recalcul, 3 s au premier calcul après démarrage).

**Limite assumée : les arrondissements.** Aucune limite officielle d'arrondissement n'existe en données ouvertes (OSM les classe « à faire »). L'outil utilise une **grille synthétique 4×3** dont la case centrale porte le nom de Baskuy ; elle est étiquetée comme telle partout (carte, plans imprimables, jeu ouvert). Il suffit de déposer des limites vérifiées dans `data/zone/arrondissements.geojson` pour la remplacer, sans changer de code.

## 5. Application terrain et vie privée

- **Hors connexion de bout en bout** : application préchargée par le service worker (code, WASM, modèles), signalement enregistré dans IndexedDB, synchronisation automatique au retour du réseau (Background Sync, avec repli à l'ouverture), identifiant UUID créé sur le téléphone : un renvoi ne crée **jamais de doublon**.
- **Floutage sur le téléphone, avant tout stockage** : visages (BlazeFace full range), personnes et véhicules (EfficientDet-Lite2), plaques (analyse d'image dédiée, MediaPipe n'ayant pas de détecteur de plaques), sur l'image entière et sur des tuiles qui se chevauchent, puis aperçu modifiable au doigt. L'image est réencodée (EXIF supprimés) ; l'original n'est jamais écrit dans IndexedDB ni envoyé, et le serveur refuse toute photo contenant des EXIF.
- Sur la photo de rue de la démonstration : **20 zones masquées** (1 visage, 11 personnes, 7 véhicules, 1 plaque), entièrement hors ligne.
- Le nom et l'identifiant de l'agent ne quittent jamais la PWA ; la plateforme ne connaît qu'un identifiant d'appareil.

![Floutage hors ligne sur le téléphone](figures/pwa-floutage.png)

## 6. Vérification et pièges

Tous les signalements (PWA, imports GeoJSON, CSV ou Excel via l'import intelligent) passent par **le même circuit** : `REÇU → À VÉRIFIER → CONFIRMER / FUSIONNER / REJETER`.

- **Contrôles automatiques et déterministes** : GeoJSON ou champs mal formés (rejet journalisé, sans plantage), coordonnées invalides ou hors de la commune, date future ou trop ancienne, précision GPS insuffisante, volume aberrant, renvoi d'un identifiant déjà reçu, **vitesse impossible** entre deux signalements d'un même appareil, rafale, doublon probable (distance et fenêtre de temps paramétrées), photo répétée.
- **Décision humaine obligatoire** : le score de priorité trie la file Laabal, il ne valide jamais. Un doublon est signalé, jamais fusionné en silence. Seuls les dépotoirs **confirmés** entrent dans les tournées.
- **Résultat** : les 40 cas de `tests/fixtures/pieges/` (générés par `app.synth`) sont tous traités comme attendu ; un fichier GeoJSON tronqué est déclaré illisible sans arrêter la plateforme.

![File de vérification Laabal, filtre « suspects »](figures/file-laabal.png)

## 7. Plan de gestion

**Modélisation en théorie des graphes.** Le réseau routier OSM est un graphe G = (V, E) d'environ 84 000 sommets (carrefours). Deux pondérations : le graphe des **charrettes** (non orienté, poids = longueur en m) et celui des **camions** (orienté pour les sens uniques, poids = temps de parcours selon la saison, les arêtes barrées étant retirées). Par défaut (`optimisation.algorithme: graphes`), le plan n'utilise que des algorithmes de graphes explicites (`backend/app/plan/graphes.py`) :

| Étape | Algorithme | Rôle |
|---|---|---|
| Distances | **Dijkstra** multi-sources à rayon borné (portée des charrettes) ; Dijkstra entre arrêts des camions | distance réseau maille → point ; matrice des temps des tournées |
| Connexité | **Composantes fortement connexes** | sommets isolés par les routes barrées ou les pluies |
| Points de regroupement | **p-médiane capacitée** : glouton d'ajout puis **substitution de sommets de Teitz & Bart** (2 passes) | minimiser la distance réseau pondérée par le volume, sous capacité, points imposés et stabilité |
| Voyages des camions | **Économies de Clarke & Wright** autour du CTVD, voyages lourds réservés aux grands camions | regrouper les arrêts en voyages pleins |
| Amélioration | **2-opt**, **Or-opt** (intra-voyage) et **relocate** (inter-voyages) | raccourcir chaque voyage, supprimer des allers-retours au CTVD |
| Affectation | **First-fit decreasing** (bin packing sur 8 h) | répartir les voyages entre camions disponibles |

Les recherches locales s'arrêtent après un nombre **fixe** de passes : même entrée ⇒ même plan. OR-Tools (CP-SAT et Routing) reste disponible pour comparaison (`optimisation.algorithme: ortools`, bouton « Comparer les deux algorithmes » du tableau de bord). Sur la base de démonstration, même scénario de référence :

| Indicateur | Théorie des graphes | OR-Tools |
|---|---:|---:|
| Collecte planifiée (t/j) | **620,8** | 618,5 |
| Couverture de la pré-collecte | **94,8 %** | 94,5 % |
| Kilomètres par jour | **2 592** | 2 690 |
| Coût par tonne (FCFA) | **5 871** | 6 268 |
| Camions utilisés | **26** | 27 |
| Temps de calcul | 22,6 s | 20,3 s |

Étapes du calcul :

1. **Demande** par maille de 300 m (section 4), avec la part pré-collectée selon le taux d'abonnement (40 % par hypothèse).
2. **Candidats** : emplacements accessibles aux camions sur le graphe routier, espacés de 400 m ; candidats supplémentaires par **clustering** (HDBSCAN puis K-moyennes contraintes) dans un quartier ajouté.
3. **Placement** des points de regroupement : p-médiane sous contraintes de capacité (30 m³) et de portée des charrettes (1,5 km **sur le réseau**), par arrondissement — Teitz & Bart sur les distances Dijkstra (ou CP-SAT en mode OR-Tools), amorcé par un glouton qui sert aussi de repli.
4. **Calendrier** de vidage (tous les 2 jours) équilibré entre les jours du cycle.
5. **Tournées** : problème de tournées avec capacités et voyages multiples vers le CTVD — Clarke & Wright + 2-opt + Or-opt + relocate (ou OR-Tools Routing en mode comparaison) ; le meilleur des deux entre ce résultat et le repli « plus proche voisin + vidage quand plein » est retenu. Les routes barrées sur la carte sont retirées du graphe ; en saison des pluies, **toutes les voies ralentissent** (−20 % par défaut, réglable) et les voies non revêtues sont en plus pénalisées (×3, réglable) ou déclarées impraticables.
   - **Points ajoutés par l'opérateur** : un point de regroupement placé à la main sur la carte est **imposé** au placement (CP-SAT et repli glouton) ; la demande et les tournées se réorganisent autour de lui.
6. **Stabilité** : pénalité de changement par rapport au plan précédent, différence avant/après affichée (points conservés, ajoutés, retirés).
7. **Contrôles de cohérence** après chaque calcul : capacités des points et des camions, aucun camion en panne affecté, aucun tronçon fermé emprunté (vérifié a posteriori sur les arcs parcourus), durée de travail, budget mensuel, temps de calcul < 30 s, et **besoins non servis listés avec leur raison** (le plan reste exécutable quand les moyens manquent).

![Contrôles de cohérence du plan de référence](figures/controles-reference.png)

## 8. Simulation multi-acteurs

Pas journalier, graine fixe, 90 jours × 5 tirages (≈ 3 s pour toute la ville) ; détail dans `docs/SIMULATION.md`.

| Acteur | Comportements modélisés |
|---|---|
| Ménages (agrégés par voisinage de point) | Production modulée (socio-économie, pluies, fêtes) ; abonnement qui dépend du prix, de la distance, de la régularité observée et du voisinage ; dépôt sauvage plus probable si le point est loin, saturé, non surveillé ou près d'un dépotoir abandonné |
| Pré-collecteurs | Parc mixte, capacité × rotations, détours vers les points voisins si le point est plein, rentabilité |
| Brigade Laabal | File priorisée (volume, lieux sensibles OSM à moins de 150 m, fiabilité de la source), vérification, nettoyage des petits dépôts, pièges signalés |
| Mairie | Pannes et maintenance, réserve et location, budget avec mode économie, fréquences dynamiques |

![Indicateurs de la simulation, avec bandes P10–P90](figures/simulation.png)

**Moteur multi-acteurs Mesa et comparaison de scénarios.** Un second moteur (`backend/app/simulation_mesa/`) implémente explicitement les six agents de la spécification avec Mesa 3 : `MenageGroupAgent` (production, abonnement révisé chaque semaine selon le tarif, la distance au point et la qualité de service observée, dépôts sauvages des non-abonnés), `PreCollecteurAgent` (capacité, rotations, rentabilité mensuelle), `PointRegroupementAgent` (stock, saturation à 80 %, débordement), `CamionAgent` (capacité, voyages, pannes aléatoires ou imposées), `BrigadeLaabalAgent` (résorption selon capacité, renfort de crise) et `MairieAgent` (affectation de la flotte, mode économie budgétaire, location). Les événements (panne, pluies, nouveau quartier, coupe budgétaire / flotte réduite) s'appliquent en cours de simulation ; le bilan matière est contrôlé chaque jour (écart nul dans les tests). Sur Baskuy (491 295 habitants estimés, 5 tirages × 90 jours), un calcul prend **1,4 s** : avec une panne au jour 10 et des pluies des jours 20 à 60, la collecte atteint 7 699 t [P10–P90 : 7 630–7 763] ; sans les pluies, elle monte à 8 132 t (+5,6 %) et le coût par tonne baisse de 12,2 %. La page **Comparer des scénarios** permet de figer un résultat (B) et de le comparer au scénario actif (A), avec les volumes non servis par motif exact ; elle reste démontrable avec un jeu factice étiqueté « synthétique » si l'API est arrêtée.

## 9. Intelligence artificielle (assistance, jamais décision)

- **Diagnostic de crise** déterministe et chiffré : sur la crise de la répétition, « 231 t/jour ne peuvent pas être enlevées (53 points touchés) ; 1 point de regroupement n'est plus accessible aux camions », avec la perte de capacité due aux 5 camions en panne.
- **Arbitrage multi-objectif NSGA-II** (tonnage, risque sanitaire, coût) sur la simulation : 12 compromis en 8,9 s, par exemple « louer 10 camions, envoyer 21 % de la brigade Laabal sur les points saturés ».
- **Prédiction LightGBM** des dépôts par maille : la chaîne est prête mais **se replie sur la densité** tant que les signalements vérifiés sont trop peu nombreux ; on ne fait pas semblant.
- **Clustering** des candidats pour un nouveau quartier ; **console IA** qui traduit une consigne en français en événements de simulation (aperçu avant injection).

## 10. Résultats des scénarios

Plan, puis simulation de 90 jours (5 tirages), base de démonstration du 18/11/2026 (`python -m app.rapport --scenarios …`, détail complet en annexe).

| Scénario | Collecte planifiée (t/j) | Couverture pré-collecte | Collecte simulée sur 90 j (t), moyenne [P10–P90] |
|---|---:|---:|---:|
| Référence | 611,1 | 93,9 % | 63 377 [62 838–63 880] |
| Panne de camions (−30 %) | 538,7 | 93,9 % | 44 194 [43 581–44 909] |
| Saison des pluies | 603,9 | 92,1 % | 63 376 [62 839–63 880] |
| Nouveau quartier (exemple) | 613,8 | 93,5 % | 63 376 [62 835–63 881] |
| Budget réduit (−25 %) | 611,2 | 94,0 % | 63 377 [62 838–63 881] |
| Hausse des abonnements (prix réduit) | 757,3 | 87,4 % | 63 381 [62 841–63 886] |
| Crise combinée (répétition jury) | 482,1 | 91,7 % | 44 192 [43 578–44 907] |

**Lecture.**

- Le **plan** réagit à chaque levier : les pannes (−12 %) et la crise combinée (−21 %) réduisent la collecte planifiée ; la baisse des prix d'abonnement augmente la pré-collecte (+24 % de tonnage planifié), mais la couverture baisse à 87,4 % car les 150 points atteignent leur capacité. Il faut alors plus de points ou des vidages plus fréquents.
- Dans la **simulation**, le total collecté est **plafonné par la capacité de la flotte** (≈ 704 t/j) : seuls les scénarios qui retirent des camions le font baisser (−30 %). Les autres leviers jouent sur les dépôts sauvages, l'abonnement et les coûts, pas sur ce total. Ce plafonnement, et l'effet presque nul de la saison des pluies sur ce total (contrairement à la version du modèle de 3 h, où il était de −10 %), sont à **réexaminer avec l'équipe simulation** avant la soutenance.

## 11. Robustesse face à l'épreuve du jury

Répétition automatique `data/prepare/repetition_jury.py` contre la plateforme en marche, base de démonstration réinitialisée, Open Buildings actif :

| Étape | Résultat | Temps |
|---|---|---:|
| Signalements piégés | 40/40 conformes | 0,8 s |
| Import GeoJSON cassé | « fichier illisible », sans plantage | 0,0 s |
| Plan de référence | 613 t/j, contrôles verts | 22,3 s |
| Événements en direct : 5 bennes en panne, pluies (−20 % de vitesse sur toutes les voies), voie revêtue fermée, quartier de 30 000 hab. | contrôles verts, voie jamais empruntée, quartier desservi (29 999 hab.) | 18,4 s |
| Diagnostic de crise | 231 t/jour non enlevables, 53 points touchés, 1 point isolé par les fermetures | 0,6 s |
| Arbitrage NSGA-II | 12 compromis | 8,9 s |
| Site confirmé par Laabal → tournée | présent dans une tournée au recalcul suivant | 16,2 s |
| Simulation 90 jours × 5 tirages | collecte 37 %, dépôts sauvages −30 % | 2,5 s |
| Jeu de données ouvert | 7 fichiers valides, zip de 340 Ko | 1,1 s |
| Pont PWA | étape ignorée (pont configuré vers la PWA déployée) | — |
| **Total** | **11/11 étapes réussies** | **74 s** |

Le premier calcul après le démarrage de la plateforme prend environ 30 s (caches froids). Il faut donc **calculer une fois le plan de référence avant le passage** (`demo.ps1 -Reinitialiser` le fait). Les tests automatisés du backend (pytest, dont invariants Hypothesis) couvrent pièges, contrat PWA, pont, plan, simulation, IA, exports et Open Buildings.

![Crise : quartier dessiné, plan recalculé, besoins non servis expliqués](figures/non-servis-crise.png)

## 12. Jeu de données ouvert

`python -m app.export` produit et **valide** (sinon n'écrit rien) dans `data/open/` ; également servi par `GET /api/export/jeu_ouvert.zip`.

| Fichier | Éléments (base de démo) | Origine |
|---|---:|---|
| `signalements_verifies.geojson` | confirmés par Laabal sur le terrain | terrain |
| `signalements_synthetiques.geojson` | ≈ 450 (pièges hors commune écartés) | synthétique |
| `points_regroupement.geojson` | 150 | estimée |
| `tournees.geojson` | ≈ 52 tracés sur le réseau | estimée |
| `besoins_non_servis.geojson` | 16 | estimée |
| `demande_mailles.geojson` | 5 553 mailles de 300 m, avec bâtiments et surface bâtie | estimée |
| `arrondissements.geojson` | 12 zones avec indicateurs (limites synthétiques signalées) | estimée |

S'y ajoutent `datapackage.json` (Frictionless : schéma des champs avec unités, licences, sources), un `LISEZMOI.md` et le brouillon `export_osm_a_examiner.osm` (jamais téléversé automatiquement). La validation refuse tout champ identifiant (appareil, équipe, agent, photo, empreinte, commentaire, motif) et toute coordonnée hors de la commune : c'est elle qui a écarté les pièges aux coordonnées inversées du fichier synthétique.

## 13. Limites et suites

- **À confirmer avec la mairie** : population, production par habitant, flotte, coûts, budget, positions du garage et du CTVD (approximatives), centres de collecte existants.
- **Limites d'arrondissements** réelles à fournir (grille synthétique aujourd'hui).
- **Simulation** : plafonnement de la collecte par la flotte et effet de la saison des pluies à réexaminer (section 10) ; calibration des comportements sur des observations de terrain (calibration bayésienne prévue).
- **Bâti** : Open Buildings ne distingue pas l'usage des bâtiments ; le plafond de 600 m² est une approximation, à croiser avec les usages OSM.
- **Floutage** : aucune détection n'est parfaite (profil, contre-jour, plaque lointaine) ; l'aperçu modifiable reste la garantie finale.
- **Suites** : collecte terrain réelle avec la PWA, validation des tags OSM avec la communauté du Burkina, déploiement sur un serveur de la commune.

## 14. Sources

- Burkina24, « Brigade Laabal : un an de lutte contre l'incivisme au service de l'ordre public », 9 janvier 2026.
- Mémoires et études sur la gestion des déchets solides à Ouagadougou (pré-collecte, centres de collecte, CTVD de Polesgo), memoireonline.com, 2012–2020.
- Google Research, *Open Buildings* v3, https://sites.research.google/open-buildings/ (CC BY 4.0 / ODbL).
- © contributeurs OpenStreetMap, https://www.openstreetmap.org/copyright (ODbL).
- Overture Maps Foundation, notes de version du thème Buildings (intégration de Google Open Buildings), décembre 2023.

## Annexe — rapport de gestion généré

Le rapport de gestion détaillé (contrôles et besoins non servis par scénario, tournées de Baskuy, diagnostics, hypothèses) est régénéré par `python -m app.rapport` : [`RAPPORT.md`](RAPPORT.md).

![Stock de dépôts sauvages estimé, par scénario](figures/stocks.svg)

![Collecte totale simulée, par scénario](figures/collecte.svg)

# Plan — « Assainissement de Ouaga » (hackathon, équipe de 3)

## Contexte
Hackathon qui démarre demain matin. Sujet : un outil libre d'aide à la décision pour la gestion des déchets de Ouagadougou. Il couvre le signalement des dépotoirs sauvages, la vérification, le plan de gestion (points de regroupement et tournées) et une simulation multi-agents (ménages, pré-collecteurs, brigade Laabal, mairie). Une équipe concurrente traite le même sujet. Objectif : un produit solide et démontrable, pas un prototype.

La simulation couvre **toute la ville**. Le **plan détaillé et imprimable** porte sur un arrondissement que l'on choisit (Baskuy par défaut), et il est générable pour chacun des 12.

Le dossier de travail est vide : on part de zéro.

**Flux :** CAPTURER → SYNCHRONISER → VÉRIFIER → PLANIFIER → SIMULER → DÉCIDER

**Hypothèses à vérifier dès demain matin :**
- Le règlement autorise-t-il du code ou des données préparés à l'avance ? Si non, ce soir on ne fait que télécharger et lire de la doc.
- Durée exacte du hackathon : les phases sont exprimées en pourcentage du temps.

## Principes de conception (ce qui rend la démo crédible)
1. **Origine de chaque donnée.** Chaque donnée porte une étiquette `synthétique`, `estimée` ou `terrain`, visible partout (carte, tableaux, exports). Tout paramètre provisoire est marqué « à confirmer avec la mairie ».
2. **Une décision humaine avant l'opérationnel.** Seuls les dépotoirs **confirmés par Laabal** entrent dans les tournées. Les scores servent à **trier** la file, jamais à valider automatiquement. Un doublon n'est jamais fusionné en silence.
3. **Traçabilité.** Chaque dossier et chaque décision gardent leur motif, l'équipe, l'horodatage et l'historique. Les cas douteux restent « à vérifier ».
4. **Le plan reste exécutable même sans assez de moyens.** On affiche les **besoins non servis** avec une raison concrète, au lieu d'échouer.
5. **Autonome.** Tout fonctionne sans service distant : graphe routier en cache local, calcul à durée limitée, **solution de repli** si le solveur bloque.
6. **Tranches verticales.** Chaque étape livrée fonctionne de bout en bout avant d'ajouter la suivante.
7. **L'IA assiste, elle ne décide pas.** Chaque modèle a un repli déterministe, explique ce qu'il produit, et ses sorties sont étiquetées `estimée`.

## Différenciateurs face à l'équipe adverse
- **Fermetures de routes en direct.** Le calcul se fait sur un graphe local plutôt qu'un service de routage figé. Le jury ferme un tronçon et il disparaît du calcul en quelques secondes. Un profil pluie pénalise les voies `surface=unpaved` et `tracktype`.
- **Pièges rejetés avec leur motif**, une file Laabal claire et un journal de décisions.
- **Plan stable.** Le recalcul part du plan précédent, avec une pénalité de changement, et la différence avant / après s'affiche sur la carte et par quartier.
- **Diagnostic de crise chiffré**, suivi d'un arbitrage multi-objectif (voir la couche IA).
- **Confidentialité sur le téléphone.** Floutage automatique, puis manuel. L'EXIF est retiré et l'original n'est jamais stocké. **On le prouve dans les outils réseau du navigateur.**
- `docker compose up` (ou un seul script) suffit, la graine est fixe, et le YAML est documenté et versionné.

## Stack retenue
| Brique | Choix | Pourquoi |
|---|---|---|
| API | **Python 3.12 + FastAPI + Pydantic v2** | Validation, JSON Schema et documentation des paramètres sont générés automatiquement. |
| Stockage | **SQLite** (un seul fichier, avec SpatiaLite en option) + GeoPandas/Shapely | Autonome et portable pour la démo. GeoJSON pour les échanges, YAML versionné pour les paramètres. |
| Graphe routier | **osmnx** (à partir d'un instantané OSM de Ouaga) → graphe **igraph / scipy.sparse.csgraph**, distances en cache sur disque | Fermetures et pénalités appliquées **directement au graphe**. On ne reconstruit que si la zone ou le réseau change. |
| Optimisation | **OR-Tools** : CP-SAT (couverture / p-médiane), Routing (tournées avec capacités) | Durée limitée et démarrage à chaud. Repli : glouton puis amélioration locale. |
| Simulation | **Mesa 3**, agents regroupés par quartier, pas d'un jour, graine fixe + version vectorisée NumPy | Le changement d'échelle vers toute la ville reste rapide, et l'évaluation tient en moins de 2 s pour l'arbitrage. |
| IA / apprentissage automatique | **LightGBM**, **scikit-learn** (HDBSCAN, processus gaussien), `k-means-constrained`, **pymoo** (NSGA-II), bandit en NumPy, **SHAP**, `h3` | Tout tourne sur CPU, aucun GPU nécessaire. |
| PWA terrain | **React + TypeScript + Vite**, Workbox, **Dexie (IndexedDB)**, fond de carte **PMTiles** | Installable et hors connexion, avec ressources préchargées. |
| Floutage | **MediaPipe Face Detector** + **YOLOv8n plaques (ONNX, onnxruntime-web)** | Sur le téléphone, avant tout stockage. |
| Tableau de bord | **React + MapLibre GL + deck.gl**, formulaire généré depuis le JSON Schema, **ECharts**, outil de dessin de polygone (`maplibre-gl-draw` / terra-draw), vue imprimable en CSS print | Carte, paramètres, événements et résultats dans un même parcours. |
| Qualité | pytest + Hypothesis (invariants), Vitest, Playwright (parcours PWA hors ligne), GitHub Actions | Prouve la cohérence face au jeu de test caché. |

## Arborescence
```
ouaga-assainissement/
├── docker-compose.yml  (api + web)      LICENSE (MIT)    README.md
├── params/
│   ├── base.yaml            # unités, sources, valeurs provisoires « à confirmer mairie »
│   ├── calibrated.yaml      # sortie de la calibration (8.4)
│   ├── scenarios/*.yaml     # surcharges : panne_camions, saison_pluies, nouveau_quartier…
│   └── SCHEMA.md            # généré depuis Pydantic
├── data/
│   ├── snapshots/           # instantanés OSM et Open Buildings datés + attribution
│   ├── prepare/             # ETL : graphe, mailles, demande
│   ├── synthetic/           # jeu synthétique clairement étiqueté
│   └── open/                # signalements_verifies.geojson / signalements_synthetiques.geojson
├── backend/app/
│   ├── api/                 # reports, review (Laabal), plan, scenarios, events, simulate, export
│   ├── params/              # modèles Pydantic + fusion YAML
│   ├── ingest/              # circuit commun PWA / GeoJSON, validation, journal des rejets
│   ├── geo/                 # graphe, cache des distances, fermetures et pénalités, mailles
│   ├── optim/               # candidates, facility (CP-SAT + glouton), routing (VRP + repli), stability, checks
│   ├── sim/                 # agents Mesa + simulateur vectorisé rapide
│   └── ai/                  # predict, candidates, bandit, calibrate, healing/{diagnose,arbitrate}
├── apps/terrain/            # PWA
├── apps/dashboard/          # tableau de bord mairie
├── tests/fixtures/pieges/   # nos propres pièges
└── docs/                    # rapport, limites, licences, export OSM à examiner
```

## Modules en détail

### 1. Socle et données
- **Zone configurable :** limites de la ville et des arrondissements depuis OSM (`admin_level`, à vérifier visuellement). Baskuy par défaut pour le plan détaillé.
- **OSM :** routes et attributs utiles (`highway`, `surface`, `tracktype`, `oneway`), géométries projetées et nettoyées, graphe local en cache. Lieux clés comme le CTVD de Polesgo et les centres de transit : à confirmer avec la mairie, saisis comme paramètres.
- **Open Buildings :** empreintes filtrées par zone et par score de confiance, agrégées par maille de 100 m et par quartier. La demande est estimée à partir du bâti, puis calée sur une **valeur de population provisoire**. Ce n'est pas un recensement, et c'est étiqueté `estimée`.
- **Jeu synthétique étiqueté** de référence + signalements terrain collectés par l'équipe (une demi-journée de collecte réelle, fort atout devant le jury).

### 2. PWA terrain : signaler, protéger, synchroniser
- **Capture hors connexion :**
  - champs : GPS, précision, date et heure, type de dépôt, volume estimé (pictogrammes), photo **facultative** avec aperçu ;
  - enregistrement dans IndexedDB, récupéré après fermeture et réouverture de l'app ;
  - **un UUID généré sur le téléphone** pour chaque signalement : renvoyer le même signalement ne crée pas de doublon ;
  - état visible : `en attente · envoyé · erreur · à corriger` ;
  - synchronisation à la reconnexion (Background Sync, avec repli sur une tentative à l'ouverture).
- **Photo et vie privée :**
  - détection des visages et des plaques sur le téléphone, puis masquage automatique ;
  - **outil manuel** pour flouter des zones supplémentaires, et l'utilisateur valide l'aperçu ;
  - si la détection échoue, on garde le signalement **sans photo** ;
  - l'image est réencodée dans un canvas, ce qui supprime l'EXIF ;
  - **l'original n'est jamais écrit dans IndexedDB ni envoyé sur le réseau.**

### 3. Circuit commun d'ingestion et de vérification (PWA et imports GeoJSON)
`REÇU → À VÉRIFIER → DÉCISION : CONFIRMER / FUSIONNER / REJETER`
- **Contrôles automatiques et déterministes :**
  - GeoJSON ou champs mal formés : rejet technique journalisé, **sans faire planter l'import** ;
  - coordonnées invalides ou hors périmètre : rejet avec motif ;
  - date dans le futur ou incohérente, précision GPS insuffisante, valeurs aberrantes ;
  - UUID déjà reçu : on ignore le doublon, sans erreur ;
  - **vitesse impossible** entre deux signalements du même appareil, ou trop de signalements par heure : marqué suspect ;
  - doublon probable par distance et fenêtre de temps (en paramètres) : **signalé, jamais fusionné automatiquement** ;
  - empreinte perceptuelle des photos *déjà floutées* pour repérer les photos répétées (facultatif). Une vérification CLIP « tas de déchets » est un bonus.
- **Score de priorité :** il sert uniquement à trier la file Laabal, et ses raisons sont affichées.
- **Décision Laabal :** confirmer, fusionner ou rejeter avec un motif, en gardant l'équipe, l'horodatage et l'historique. Un faux signalement plausible reste en attente de vérification terrain. Les suspects sont affichés mais **n'entrent pas dans le calcul opérationnel**.

### 4. Planificateur
- **Candidats :** carrefours et espaces libres OSM, complétés par le clustering IA (8.2), puis recalés sur le graphe routier accessible aux camions.
- **Points de regroupement :** couverture / p-médiane. On choisit au plus K candidats autorisés pour minimiser la distance de marche, ou maximiser la demande couverte, sous contraintes de capacité et de distance maximale pour les pré-collecteurs. CP-SAT avec durée limitée, **repli glouton puis amélioration locale**.
  - La demande opérationnelle comprend le bâti estimé et les dépotoirs confirmés.
  - La demande anticipée (8.1) n'intervient que dans le placement stratégique, étiquetée `estimée`.
- **Tournées :** problème de tournées avec capacités. Données : dépôt, charges, flotte disponible, capacité, durée de service, fréquence, budget, matrice de distances sur le réseau. OR-Tools avec durée limitée et démarrage à chaud.
  - **Un camion en panne n'est jamais affecté.**
  - Les tronçons fermés sont retirés, les tronçons à risque sont pénalisés.
  - Repli si le solveur bloque : plus proche voisin puis 2-opt.
- **Stabilité :** pénalité sur chaque point ou affectation modifié par rapport au plan précédent.
- **Contrôles de cohérence après chaque calcul :** capacités, budget, aucun tronçon fermé utilisé, aucun camion en panne, **sites et volumes non servis avec leur raison** (capacité, isolement, budget), temps de calcul mesuré.
- Découpage par arrondissement et calcul en parallèle. Cible : **moins de 30 s**.

### 5. Simulation multi-acteurs (pas d'un jour, graine fixe)
- **Ménages** (regroupés par quartier) : produisent les déchets. L'abonnement et les dépôts sauvages suivent des hypothèses documentées (prix, distance au point de regroupement).
- **Pré-collecteurs :** collectent et alimentent les points de regroupement selon leur capacité et leurs rotations, sous un seuil de rentabilité.
- **Laabal :** traite les dépotoirs confirmés et prioritaires selon sa capacité journalière.
- **Mairie et camions :** affectation de la flotte disponible, budget et fréquences du plan, pannes.
- **Événements :** un événement modifie les paramètres ou le graphe, puis relance le calcul en réutilisant le cache.
- **Indicateurs :** déchets produits, collectés et accumulés, couverture des ménages, taux d'abonnement, dépotoirs actifs, kilomètres, coûts et coût par tonne.
- Même graine pour comparer deux hypothèses avec des événements identiques.

### 6. Paramètres et scénarios
- `base.yaml` est le seul fichier de référence. Pour chaque champ : unité, source, plage valide et statut (`provisoire`, `confirmé`). Un scénario est une surcharge de ce fichier.
- Scénarios prêts pour la démo : `panne_camions`, `saison_pluies` (pénalités et fermetures), `nouveau_quartier` (polygone, demande et raccordement au réseau), `budget_reduit`, `hausse_abonnements`.

### 7. Tableau de bord mairie
- **Carte :**
  - signalements en attente, confirmés et rejetés (avec motif) ;
  - dépotoirs confirmés ;
  - points de regroupement et rayons de couverture ;
  - tournées colorées par camion ;
  - routes fermées ;
  - **sites non servis** ;
  - origine de chaque donnée.
- **Commandes :**
  - panne ou remise en service d'un camion ;
  - saison des pluies et fermeture de tronçons (clic sur la carte) ;
  - **dessin d'un polygone pour ajouter un quartier** ;
  - flotte, fréquence et budget ;
  - import GeoJSON ;
  - paramètres YAML via le formulaire.
- **Après chaque recalcul :**
  - contrôles de cohérence et temps de calcul ;
  - différence avant / après sur la carte et dans un tableau par quartier ;
  - volumes produits, collectés et restants, couverture et fréquence ;
  - kilomètres, coûts et budget consommé ;
  - non-servis avec leur raison ;
  - diagnostic IA et front de Pareto (8.5) ;
  - importance des variables (SHAP) pour la prédiction.
- **Plan imprimable de l'arrondissement :** points, tournées par jour, charges, coûts, secteurs prioritaires.
- File de modération Laabal.

### 8. Couche IA (`backend/app/ai/`)
Chaque modèle a un **repli déterministe**, et ses sorties sont étiquetées `estimée`.

**8.1 Prédiction des dépôts sauvages : LightGBM**
- Grille de mailles de 100 m (H3 résolution 9), inférence en moins de 10 ms.
- **Variables :** densité du bâti, distance au point de regroupement, taux d'abonnement, saison, historique des signalements sur 7 et 30 jours, distance aux marchés et aux caniveaux.
- **Sortie :** probabilité d'apparition et volume journalier. Elle alimente le **placement stratégique** pour éviter les débordements.
- **Données d'entraînement :** les sorties du simulateur plus les signalements terrain. On le dit clairement dans le rapport.
- **Validation :** découpage dans le temps et dans l'espace (AUC et calibration), comparée à une référence « densité seule ».

**8.2 Clustering des candidats**
- HDBSCAN pondéré par la demande, puis K-Means sous contrainte de taille.
- Les centres sont recalés sur le réseau accessible aux camions.
- Utilisé en particulier pour le **nouveau quartier** : candidats générés uniquement dans le polygone, points existants figés.

**8.3 Ajustement adaptatif des coûts de tournée : bandit contextuel**
- Thompson Sampling ou LinUCB.
- **Contexte :** pluie, heure de pointe, part de voies non revêtues, état de la flotte, remplissage observé.
- **Choix possibles :** quelques combinaisons de poids pour la matrice OR-Tools.
- **Récompense :** tonnage, moins une pénalité de budget, moins une pénalité de débordement.
- Appris **hors ligne contre le simulateur**. En direct on ne fait qu'exploiter, avec démarrage à chaud conservé. Repli : les poids de `base.yaml`.

**8.4 Calibration des agents**
- Modèle de substitution (processus gaussien) et optimisation bayésienne sur les paramètres de comportement : consentement à payer selon la distance, seuil de rentabilité des pré-collecteurs, propension à jeter en dépotoir.
- Calée sur les observations terrain, avec les intervalles d'incertitude, et écrite dans `calibrated.yaml`.

**8.5 Auto-réparation en crise** (avant la relance d'OR-Tools)
- **Diagnostic déterministe :**
  - bilan capacité / demande par arrondissement ;
  - points isolés repérés par les composantes connexes du graphe filtré ;
  - points saturés.
  - Le message est chiffré, par exemple « -2 camions = -18 t/j ; 4 points isolés par voies non revêtues inondées ».
- **Arbitrage NSGA-II (pymoo)** sur le simulateur vectorisé, en moins de 2 s, avec trois objectifs : tonnage, risque sanitaire pondéré (marchés, écoles, caniveaux) et coût. Les stratégies testées :
  - réallocation de Laabal vers les points saturés ;
  - dégradation maîtrisée dans les zones peu denses ;
  - reroutage préventif avec pénalité d'enlisement.
- Le compromis recommandé est transmis à OR-Tools sous forme de contraintes et de poids. Le front de Pareto s'affiche.

**Priorités IA :**
- **Indispensable :** 8.5 diagnostic, 8.2, 8.1.
- **Fort impact :** NSGA-II, 8.3.
- **Bonus :** 8.4. On peut la remplacer par un calage manuel documenté.

### 9. Données ouvertes, licences et bien commun
- Code sous **MIT**. Exports **séparés** : `signalements_verifies.geojson` et `signalements_synthetiques.geojson`. Attribution et licences des sources : OSM en ODbL, Open Buildings selon sa licence, à vérifier et documenter.
- **Règle OSM :** on prépare un **export à examiner** (fichier compatible JOSM et documentation), **sans téléversement automatique**. Avant tout versement : vérification sur le terrain des sites et des accès, choix des tags sur le wiki OSM, et respect des règles d'import (discussion avec la communauté OSM du Burkina).
- Le simulateur est réutilisable par une autre commune avec sa zone, son instantané OSM et son `base.yaml`, sans toucher au code.
- Les limites sont documentées : données synthétiques et estimations provisoires jusqu'à validation par les équipes locales.

## Répartition dans le trio
- **Personne A — Graphe, optimisation, simulation :** ETL du graphe et cache des distances, fermetures et pénalités, points de regroupement, tournées et replis, stabilité, Mesa et simulateur vectorisé, bandit (8.3).
- **Personne B — API, ingestion, fiabilité, IA :** SQLite et API, circuit d'ingestion, décisions Laabal et journal, tests des pièges et invariants, CI. Côté IA : LightGBM (8.1), candidats (8.2), auto-réparation (8.5), calibration (8.4).
- **Personne C — PWA, tableau de bord, récit :** PWA hors ligne et floutage, carte et commandes, comparaison, vue imprimable, vidéo.
- **Rapport :** chacun rédige sa partie, C assemble.

## Ordre de construction (tranches verticales, chacune présentable)
- **P0, ce soir (si autorisé) :** instantanés OSM et Open Buildings de Ouaga, modèles ONNX et MediaPipe, construction du graphe en cache, squelette du dépôt.
- **T1, Socle (environ 10 %) :** dépôt, zone configurable, `base.yaml` avec unités, sources et valeurs provisoires, scénario de référence et données synthétiques étiquetées.
- **T2, Signalements (environ 15 %) :** schéma GeoJSON, ingestion commune, UUID, file et décisions Laabal, journal des rejets, **tests des pièges**. En parallèle, C fait une première PWA et l'équipe part en **collecte terrain**.
- **T3, Planificateur (environ 20 %) :** candidats, points de regroupement, tournées, capacités, fréquences, coûts, pannes et fermetures, replis, contrôles et non-servis.
- **T4, Tableau de bord (environ 15 %) :** carte, filtres par statut, paramètres, recalcul, comparaison avant / après, plan imprimable, dessin de polygone.
- **T5, Simulation et IA (environ 20 %) :** évolution quotidienne, acteurs, indicateurs, événements. Puis LightGBM, diagnostic, NSGA-II et bandit selon les priorités.
- **T6, PWA finalisée (en parallèle de T3 à T5, personne C) :** installation, cache, file persistante, aperçu, floutage auto et manuel, reprise de synchronisation.
- **T7, Livraison (environ 20 %) :** **répétition chronométrée de l'épreuve du jury**, exports GeoJSON, licences, README, rapport (démarche, paramètres, scénarios, résultats, limites), vidéo de 3 min, gel du code.

## Vérification (scénario du jury et critères de réussite)
1. **Téléphone :** mode avion → enregistrer → fermer et rouvrir → synchroniser à la reconnexion → renvoyer. On vérifie **zéro doublon** et **aucune photo originale ni EXIF**, ni dans IndexedDB ni dans les requêtes réseau (DevTools, avec un test Playwright automatisé).
2. **Pièges :** injection de `tests/fixtures/pieges/*.geojson`. Les fichiers mal formés sont rejetés et journalisés sans plantage. Les faux plausibles restent en attente. Les doublons sont signalés, pas fusionnés. Rien de non confirmé n'apparaît dans les tournées.
3. **Validation :** on confirme un dossier dans la file Laabal, et le site entre dans une tournée au recalcul suivant.
4. **Crise :** panne de camion + pluies + voies fermées + quartier dessiné. Recalcul cohérent en **moins de 30 s**. Contrôles verts sur les capacités, le budget, les tronçons fermés et les camions en panne. Non-servis affichés avec leur raison. Différence avant / après limitée (stabilité). Diagnostic chiffré et front de Pareto affichés.
5. **Repli :** solveur forcé en échec (durée limite à 0) et IA désactivée. Le système produit quand même un plan valide.
6. **Tests automatisés :** `pytest` (invariants Hypothesis, ingestion, validation, déterminisme à graine égale) et `vitest` / Playwright passent en CI.
7. **IA :**
   - LightGBM : AUC sur une période et une zone mises de côté supérieure à la référence, inférence ville en moins de 100 ms ;
   - le bandit fait au moins aussi bien que les poids par défaut en simulation ;
   - NSGA-II répond en moins de 2 s.
8. Répétition complète de la vidéo de 3 min : signalement → validation → tournée → changement de paramètres → plan recalculé.

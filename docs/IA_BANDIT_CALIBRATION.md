# Tournées sous la pluie et calage des comportements

## Ce que mesurent les deux expériences

Le bandit compare des plans de tournée dans le simulateur. Le calage cherche les paramètres de comportement qui reproduisent des indicateurs à des dates précises, sur un plan fixe. Les observations fournies avec le projet sont fictives. Les sorties portent l’origine `estimee`.

## Coût des tournées

Six bras remplacent uniquement `reseau.penalite_non_revetu_pluies` par 1, 1,5, 2, 3, 4 ou 5. La référence vaut 3 dans `base.yaml`. Un poids de 3 triple le temps de parcours d’une voie non revêtue sous la pluie, en plus du ralentissement de base. En saison sèche, les six bras ont le même effet. La priorité aux points saturés et la pénalité d’heure de pointe demanderaient deux nouveaux poids dans le planificateur.

Le contexte du plan de référence comprend la saison, la part des kilomètres parcourus sur des voies non revêtues, la fraction de camions disponibles et le remplissage moyen prévu des points, plafonné à 100 %. Les kilomètres sont reconstruits à partir des géométries des tournées et des longueurs des arcs du même instantané routier. Les revêtements peuvent être déduits du type de voie lorsque le tag OSM manque.

Chaque candidat est évalué sur 24 jours, avec un tirage de graine 42. La comparaison utilise les mêmes événements pour le candidat et la référence. Pour assurer la reproductibilité, le budget de temps des solveurs est fixé à zéro, ce qui sélectionne le placement et les tournées gloutons du projet. Il faudra refaire la comparaison avec le solveur utilisé en production avant une activation automatique.

La récompense est bornée à l’intervalle [0, 1].

```text
R = borner(0,5 + 0,5 × C − 0,2 × B − 0,15 × S − 0,15 × D)
```

- **C** est le tonnage collecté divisé par le tonnage généré sur l’horizon.
- **B** est le dépassement relatif du budget proratisé sur l’horizon, borné entre 0 et 1. Pour un budget nul, toute dépense d’au moins 1 FCFA donne la pénalité maximale.
- **S** est la fraction des points saturés en fin de journée, moyennée sur l’horizon.
- **D** est le tonnage ajouté aux dépôts sauvages divisé par le tonnage généré.

LinUCB ajuste une régression par bras sur la différence de récompense avec la référence. La prime d’exploration vaut 0,2 à l’entraînement. Chaque scénario fournit deux populations d’apprentissage (88 % et 112 % de la valeur initiale). Six passages mélangent ces huit contextes. Pour la validation, une troisième population est tirée entre 96 % et 104 % dans chacun des quatre scénarios. Ces quatre variantes réutilisent la même ville et le même simulateur.

La recommandation en direct utilise les coefficients enregistrés. Elle propose le poids de référence si le gain moyen de validation est nul ou négatif, si le modèle manque, si la saison est sèche ou si le gain prévu est nul ou négatif. Elle revient aussi à la référence pour un autre réseau, des fermetures, un poids initial personnalisé ou un contexte hors des plages apprises pour sa saison. La distance euclidienne au contexte d’entraînement le plus proche doit rester inférieure ou égale à 0,2. Une géométrie inexploitable entraîne le même repli.

### Résultat sur les quatre variantes réservées

| Scénario | Population simulée | Référence | Politique évaluée | Gain de score |
|---|---:|---:|---:|---:|
| Référence en saison sèche | 2 759 175 | 0,6199 | 0,6199 | 0,0000 |
| Saison des pluies | 2 686 798 | 0,5673 | 0,6041 | +0,0367 |
| Panne de camions | 2 777 457 | 0,5607 | 0,5607 | 0,0000 |
| Crise combinée | 2 742 631 | 0,5103 | 0,5464 | +0,0361 |
| **Moyenne** | | **0,5646** | **0,5828** | **+0,0182** |

L’écart-type des quatre gains appariés est de **0,0182**. Les deux gains proviennent des variantes pluvieuses, pour lesquelles le bandit propose un multiplicateur de 1. Ce poids supprime le ralentissement supplémentaire lié à la pluie dans le calcul des tournées. Le simulateur exécute ensuite les tournées produites sans mesurer indépendamment les temps de parcours. Il faut donc confronter ce poids à des trajets chronométrés sur les voies concernées. Le gain publié porte sur le score composite simulé.

## Calage sur plan fixe

Le plan d’expérience est un hypercube latin de 30 points, suivi de 20 évaluations choisies par amélioration espérée. Pour chaque jeu de paramètres, le simulateur fournit une série quotidienne. Un processus gaussien à noyau de Matérn (ν = 2,5) approxime chaque indicateur normalisé. L’objectif est la racine de la moyenne des carrés des écarts aux cibles, divisés chacun par leur échelle. L’amélioration espérée est estimée par 64 tirages. Les six points de contrôle du substitut sont évalués après l’optimisation.

| Paramètre d’abonnement | Plage explorée | Effet dans le simulateur |
|---|---:|---|
| Sensibilité à la distance | 0,05 à 1,20 par km | Réduit le taux désiré au-delà de 500 m du point |
| Vitesse d’adoption | 0,01 à 0,20 par jour | Règle la vitesse de convergence vers le taux désiré |
| Propension au dépôt sauvage | 0,10 à 0,70 | Règle la part des déchets non pris en charge qui alimente les dépôts |

Les abonnements sont comparés aux jours 7 et 90. Deux dates permettent de distinguer la vitesse d’adoption du niveau atteint. La sensibilité au prix ne serait pas identifiable ici, le prix de référence et le tarif appliqué étant égaux. Sur un plan où le taux initial d’abonnement est nul, les deux indicateurs d’abonnement restent à zéro quel que soit le calage.

La densité simulée est le nombre de dépôts **actifs estimés** divisé par la superficie du périmètre et de ses éventuelles extensions, calculée en projection locale. Le simulateur convertit un stock en nombre de sites via un volume moyen par dépôt. Les observations de terrain devront compter des sites distincts, confirmés et encore actifs à la date du relevé, sur le même périmètre. Un inventaire incomplet biaiserait le calage. La cible optionnelle `tonnage_ctvd_j` utilise le tonnage collecté du jour comme approximation des entrées au CTVD.

Les intervalles P05–P95 proviennent des minimiseurs de 64 tirages conjoints du substitut et de perturbations des cibles selon les écarts-types déclarés. Ils dépendent des bornes, du jeu de candidats, du plan et des erreurs de mesure supposées. Ils ne quantifient ni la diversité des villes ni toutes les incertitudes du simulateur.

### Résultat du calage sur Ouagadougou

Sur le plan de référence n° 1 (526,39 km²), l’écart normalisé aux cibles provisoires passe de **1,180 à 0,020**. Les erreurs de la dernière colonne comparent le substitut aux simulations sur six jeux de paramètres réservés. La précision du substitut varie selon l’indicateur.

| Indicateur | Cible fictive | Simulation initiale | Simulation calée | RMSE du substitut |
|---|---:|---:|---:|---:|
| Abonnement au jour 7 | 38,0 % | 39,0 % | 38,0 % | 0,36 point |
| Abonnement au jour 90 | 32,0 % | 34,4 % | 31,9 % | 0,27 point |
| Dépôts actifs estimés par km² au jour 90 | 12,00 | 17,55 | 12,02 | 1,98 dépôt/km² |

| Paramètre | Estimation | Intervalle P05–P95 |
|---|---:|---:|
| Sensibilité à la distance | 0,508 par km | 0,341 à 0,688 |
| Vitesse d’adoption | 0,040 par jour | 0,021 à 0,073 |
| Propension au dépôt sauvage | 25,3 % | 22,3 à 29,7 % |

Le test d’identifiabilité utilise un quartier fictif où les points sont à 1,5 km des ménages. Les mesures synthétiques sont générées à partir d’une sensibilité de 0,85 par km, d’une adoption de 0,11 par jour et d’une propension de 52 %. Avec la graine 42, le calage retrouve ces trois valeurs à respectivement 0,10 par km, 0,02 par jour et quatre points de pourcentage près. Cette vérification porte sur le fonctionnement du calage.

## Reproduire avec les données de la commune

Depuis `backend/`, sur l’instantané routier et la base SQLite de développement, exécuter les commandes ci-dessous. Le second exemple sélectionne explicitement le plan municipal de référence enregistré sous l’identifiant 1 dans la base utilisée pour cette fiche. Sans argument, le calage lit le dernier plan.

```powershell
.\.venv\Scripts\python -m app.ai.bandit
.\.venv\Scripts\python -m app.ai.calibration --plan-id 1
```

1. Compléter les caractéristiques du réseau et les signalements confirmés. Réentraîner le bandit après un changement d’instantané ou de flotte. Lire les quatre comparaisons appariées et leur dispersion dans `data/cache/modeles/bandit.json`.
2. Dans `params/observations.yaml`, remplacer les cibles et leurs incertitudes par les mesures datées, renseignées avec leur source, leur jour et le statut `mesure`. Vérifier le périmètre et l’unité de chaque mesure. Réserver une autre période d’observation pour la validation terrain.
3. Recaler sur le plan correspondant à cette période. Vérifier les écarts avant et après, les erreurs sur les points réservés et les intervalles dans `params/calibrated.yaml`.
4. Après validation, transmettre uniquement le bloc `surcharges` du fichier à `charger(scenario, surcharges)` ou au champ `surcharges` de la requête de simulation. Pour un scénario dérivé, copier le contenu de ce bloc dans le YAML du scénario avec `herite: [reference]`. Reprendre également les surcharges du plan lorsqu’il en possède.

Le routeur `app.api.ia_avancee.router` fournit les opérations suivantes une fois inclus dans l’application.

| Opération | Résultat |
|---|---|
| `POST /api/ia/bandit/entrainer` | Réentraîne hors ligne et renvoie le bilan de validation |
| `GET /api/ia/bandit/recommandation?plan_id=1` | Lit le plan et ses surcharges et propose un poids avec son motif |
| `POST /api/ia/calibration?plan_id=1` | Recale sur le plan sélectionné et écrit le YAML |

Les deux opérations portant sur un plan utilisent le dernier plan si l’identifiant est omis. La décision d’appliquer une proposition appartient à la commune.

# Prédiction des signalements de dépôts sauvages à Ouagadougou

## Résultat sur la base de développement

Le 18 novembre 2026, la base contenait 427 signalements non rejetés, du 19 octobre à 03 h 53 UTC au 17 novembre à 23 h 45 UTC. Leur étendue est inférieure à 30 jours. Sur les 4 851 mailles de demande, aucune date de référence ne dispose d’un horizon futur complet. Le nombre de mailles positives **évaluables** est donc nul. Plusieurs centaines de signalements rapprochés dans le temps ne remplacent pas plusieurs mois d’observation.

| Validation | LightGBM | Référence densité |
|---|---|---|
| Temporelle, AUC et Brier | Non calculables | Non calculables |
| Spatiale, AUC et Brier | Non calculables | Non calculables |

La préparation et la décision de repli ont pris 3,241 s. Le calcul numérique du repli a pris 0,189 ms. L’appel Python complet à `predire`, sur les 4 851 mailles déjà construites, a pris 0,221 ms en médiane sur onze appels. Le chargement du réseau, la construction du maillage et la sérialisation HTTP sont hors de ce dernier chronométrage. Ces chiffres concernent le repli. Le test automatisé exerce aussi le chemin LightGBM sur 5 000 mailles à cache géographique chaud, avec une limite de 300 ms.

## Cible et variables

Pour chaque centre de maille du planificateur (300 m par défaut), le classifieur estime la probabilité de recevoir au moins un signalement non rejeté dans les 30 jours suivants. Le régresseur estime la somme des volumes déclarés sur cet horizon divisée par 30, en m³/jour. L’événement mesuré dépend aussi de la présence des observateurs et peut concerner un dépôt déjà connu.

Les variables incluent la densité de population estimée, la longueur de voirie résidentielle et assimilée dans un rayon de 500 m, la part de longueur non revêtue et la distance au milieu de segment revêtu le plus proche. Les segments à double sens sont dédupliqués et localisés par leur milieu. S’ajoutent la distance à un point du dernier plan disponible à la date considérée, le classement de la zone parmi les besoins non servis, les distances au marché, à l’école et à la décharge les plus proches, le nombre de lieux sensibles à 500 m et la saison du scénario. Une distance de 100 km code l’absence de cible connue.

Les comptages historiques portent sur la maille et sur un rayon de 500 m, sur 7 et 30 jours. Les dates de capture **et de réception** doivent précéder ou coïncider avec la référence. Les instantanés géographiques, la population et la saison du scénario sont des hypothèses fixes. Les statuts sont ceux de l’extraction, ce qui limite la reconstitution exacte d’une situation historique.

## Entraînement, évaluation et explication

Les références sont espacées de sept jours sur les 210 derniers jours couverts au maximum. Seules les fenêtres futures complètes entrent dans les étiquettes. Le test temporel utilise les références les plus récentes et écarte les fenêtres d’entraînement dont les étiquettes empiètent sur la période de test. Le test spatial réserve des groupes de blocs de 1,5 km. La référence classe les mailles par densité ramenée entre 0 et 1. L’AUC mesure le classement et le score de Brier l’erreur quadratique sur la probabilité.

Le classifieur et le régresseur LightGBM utilisent 40 arbres et la graine des paramètres. Les trois contributions locales les plus importantes sont calculées sur le classifieur avec `pred_contrib=True`, en unités de log-odds. Elles décrivent le calcul du modèle, sans établir de causalité. Sur le jeu artificiel apprenable du test, LightGBM dépasse la référence en AUC et en Brier dans les deux découpages. Les foyers des données synthétiques de démonstration sont tirés au hasard : même une bonne AUC sur ces foyers ne démontre aucune performance terrain.

## Repli et réentraînement

Sous 30 mailles positives distinctes, en l’absence des deux classes ou d’un modèle compatible, la méthode `repli_densite` renvoie un score relatif de densité. Le volume indicatif est ce score multiplié par la production journalière estimée de la maille. Ce score est une priorité heuristique, sans calibration empirique. Toutes les sorties portent l’origine `estimee`.

Depuis `backend`, exécuter `python -m app.ai.prediction` avec l’environnement du projet. Le rapport de validation et, si l’apprentissage est possible, les deux modèles sont conservés dans `data/cache/modeles/`. Le routeur fournit `POST /api/ia/prediction/entrainer` et `GET /api/ia/prediction/mailles?scenario=reference` après montage dans l’application.

Avant un usage opérationnel, réunir quelques centaines de signalements de terrain vérifiés sur plusieurs mois et plusieurs secteurs, documenter l’effort de collecte et réévaluer séparément sur le terrain. Cette diversité est nécessaire pour réserver des périodes et blocs indépendants avec des positifs et des négatifs. Examiner alors la calibration, les deux comparaisons à la densité et les temps réels avant d’utiliser les sorties dans le placement.

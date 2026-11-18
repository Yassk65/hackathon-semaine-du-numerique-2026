# Gestion des déchets de Ouagadougou

## Synthèse

Sur 90 jours, le scénario « Référence » atteint une collecte simulée moyenne de **48 815 t**. L’écart entre « Référence » et « Crise combinée (répétition jury) » atteint **12 745 t** sur la période.

## Démarche

Placement des points et calcul des tournées, puis simulation multi-acteurs sur 90 jours.

## Paramètres clés à vérifier

| Scénario | Population | Budget mensuel (FCFA) | Saison |
|---|---:|---:|---|
| Référence | 2 700 000 | 450 000 000 | Sèche |
| Crise combinée (répétition jury) | 2 700 000 | 450 000 000 | Pluies |
| Saison des pluies | 2 700 000 | 450 000 000 | Pluies |

## Comparaison des scénarios

| Scénario | Collecte planifiée (t/j) | Couverture | Collecte simulée totale (t), moyenne [P10–P90] |
|---|---:|---:|---:|
| Référence | 614,2 | 94,6 % | 48 815 [48 761–48 905] |
| Crise combinée (répétition jury) | 434,5 | 92,0 % | 36 070 [35 775–36 481] |
| Saison des pluies | 564,6 | 92,5 % | 44 140 [44 007–44 317] |

![Stock journalier](figures/stocks.svg)

![Collecte](figures/collecte.svg)

## Référence

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 28 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 8,00 h / 8 h
- Budget mensuel respecté · OK · 120,0 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 12 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · Écart · 36,5 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées

### Plan de Baskuy

18 points · 188,1 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 2 arrêts à Baskuy · 7,84 t.
- Jour 1 · benne_tasseuse-03 · 2 arrêts à Baskuy · 16,00 t.
- Jour 1 · benne_tasseuse-04 · 1 arrêt à Baskuy · 2,98 t.
- Jour 1 · benne_tasseuse-06 · 1 arrêt à Baskuy · 2,89 t.
- Jour 1 · benne_tasseuse-07 · 3 arrêts à Baskuy · 18,73 t.
- Jour 1 · benne_tasseuse-08 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-09 · 1 arrêt à Baskuy · 2,87 t.
- Jour 1 · benne_tasseuse-10 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-12 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-16 · 1 arrêt à Baskuy · 1,90 t.
- Jour 1 · benne_tasseuse-18 · 1 arrêt à Baskuy · 5,65 t.
- Jour 1 · ampliroll-01 · 1 arrêt à Baskuy · 3,99 t.
- Jour 1 · ampliroll-08 · 1 arrêt à Baskuy · 1,51 t.
- Jour 2 · benne_tasseuse-02 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-03 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-04 · 2 arrêts à Baskuy · 15,69 t.
- Jour 2 · benne_tasseuse-07 · 3 arrêts à Baskuy · 15,67 t.
- Jour 2 · benne_tasseuse-13 · 1 arrêt à Baskuy · 3,83 t.
- Jour 2 · benne_tasseuse-19 · 1 arrêt à Baskuy · 0,18 t.
- Jour 2 · benne_tasseuse-20 · 1 arrêt à Baskuy · 3,96 t.
- Jour 2 · ampliroll-04 · 1 arrêt à Baskuy · 6,76 t.

### Diagnostic

52 point(s) pleins à ≥ 95 % au moment du vidage ; 87,4 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint).

### Hypothèses

- Ménages regroupés par point de regroupement ; ceux sans point accessible ne peuvent pas faire vider leurs déchets pré-collectés autrement qu'en dépôt sauvage.
- Le taux d'abonnement tend chaque jour vers un taux désiré qui baisse avec le prix, la distance au point (au-delà de 500 m) et les débordements récents du point.
- Les équipes de pré-collecte d'une zone diminuent sous le seuil de rentabilité et augmentent au-delà de 1,5 fois.
- Un point plein déborde : l'excédent part en dépôt sauvage.
- Les camions suivent les tournées du plan ; une panne dure 1 à 3 jours ; un camion de réserve reprend la tournée s'il en reste un.
- Une part des dépôts sauvages disparaît chaque jour hors Laabal (brûlage, récupération informelle, ruissellement).
- La brigade Laabal résorbe chaque jour sa capacité de dépôts sauvages, les zones les plus touchées d'abord.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Crise combinée (répétition jury)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 21 utilisés / 21 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 8,00 h / 8 h
- Budget mensuel respecté · OK · 80,2 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 73 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · Écart · 31,2 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 13 entrées
- Flotte disponible insuffisante (capacité ou temps de travail) · 60 entrées

### Plan de Baskuy

18 points · 211,1 m³/j affectés.

- Jour 1 · benne_tasseuse-02 · 2 arrêts à Baskuy · 13,17 t.
- Jour 1 · benne_tasseuse-03 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-04 · 2 arrêts à Baskuy · 7,90 t.
- Jour 1 · benne_tasseuse-05 · 3 arrêts à Baskuy · 19,99 t.
- Jour 1 · benne_tasseuse-06 · 2 arrêts à Baskuy · 6,95 t.
- Jour 1 · benne_tasseuse-07 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-08 · 1 arrêt à Baskuy · 6,49 t.
- Jour 1 · benne_tasseuse-10 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-11 · 1 arrêt à Baskuy · 3,89 t.
- Jour 1 · benne_tasseuse-14 · 1 arrêt à Baskuy · 3,83 t.
- Jour 1 · ampliroll-02 · 1 arrêt à Baskuy · 4,47 t.
- Jour 2 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-04 · 1 arrêt à Baskuy · 3,89 t.
- Jour 2 · benne_tasseuse-05 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-07 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-08 · 3 arrêts à Baskuy · 15,90 t.
- Jour 2 · benne_tasseuse-09 · 1 arrêt à Baskuy · 7,59 t.
- Jour 2 · benne_tasseuse-11 · 2 arrêts à Baskuy · 7,60 t.
- Jour 2 · benne_tasseuse-12 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · ampliroll-03 · 3 arrêts à Baskuy · 11,24 t.

### Diagnostic

−9 camions (21/30 disponibles) = −186 t/jour de capacité de collecte (≈ 20,7 t par camion et par jour dans ce plan) ; 259 t/jour ne peuvent pas être enlevées (60 points touchés) ; Les 21 camions disponibles sont tous engagés : chaque nouvelle panne (taux 3 %/jour) laisse une tournée non assurée

### Hypothèses

- Ménages regroupés par point de regroupement ; ceux sans point accessible ne peuvent pas faire vider leurs déchets pré-collectés autrement qu'en dépôt sauvage.
- Le taux d'abonnement tend chaque jour vers un taux désiré qui baisse avec le prix, la distance au point (au-delà de 500 m) et les débordements récents du point.
- Les équipes de pré-collecte d'une zone diminuent sous le seuil de rentabilité et augmentent au-delà de 1,5 fois.
- Un point plein déborde : l'excédent part en dépôt sauvage.
- Les camions suivent les tournées du plan ; une panne dure 1 à 3 jours ; un camion de réserve reprend la tournée s'il en reste un.
- Une part des dépôts sauvages disparaît chaque jour hors Laabal (brûlage, récupération informelle, ruissellement).
- La brigade Laabal résorbe chaque jour sa capacité de dépôts sauvages, les zones les plus touchées d'abord.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Saison des pluies

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 30 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 8,00 h / 8 h
- Budget mensuel respecté · OK · 114,9 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 39 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · Écart · 35,5 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées
- Flotte disponible insuffisante (capacité ou temps de travail) · 27 entrées

### Plan de Baskuy

18 points · 211,1 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-02 · 1 arrêt à Baskuy · 2,94 t.
- Jour 1 · benne_tasseuse-03 · 2 arrêts à Baskuy · 10,96 t.
- Jour 1 · benne_tasseuse-04 · 2 arrêts à Baskuy · 13,17 t.
- Jour 1 · benne_tasseuse-05 · 3 arrêts à Baskuy · 15,80 t.
- Jour 1 · benne_tasseuse-06 · 1 arrêt à Baskuy · 3,99 t.
- Jour 1 · benne_tasseuse-07 · 4 arrêts à Baskuy · 23,93 t.
- Jour 1 · benne_tasseuse-09 · 3 arrêts à Baskuy · 15,79 t.
- Jour 1 · benne_tasseuse-10 · 2 arrêts à Baskuy · 16,00 t.
- Jour 1 · benne_tasseuse-12 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-14 · 2 arrêts à Baskuy · 8,85 t.
- Jour 1 · ampliroll-05 · 1 arrêt à Baskuy · 0,30 t.
- Jour 2 · benne_tasseuse-05 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-07 · 2 arrêts à Baskuy · 6,95 t.
- Jour 2 · benne_tasseuse-08 · 1 arrêt à Baskuy · 7,59 t.
- Jour 2 · benne_tasseuse-09 · 1 arrêt à Baskuy · 6,75 t.
- Jour 2 · benne_tasseuse-10 · 2 arrêts à Baskuy · 11,89 t.

### Diagnostic

126 t/jour ne peuvent pas être enlevées (27 points touchés) ; Les 30 camions disponibles sont tous engagés : chaque nouvelle panne (taux 3 %/jour) laisse une tournée non assurée ; 74 point(s) pleins à ≥ 95 % au moment du vidage ; 139,9 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint).

### Hypothèses

- Ménages regroupés par point de regroupement ; ceux sans point accessible ne peuvent pas faire vider leurs déchets pré-collectés autrement qu'en dépôt sauvage.
- Le taux d'abonnement tend chaque jour vers un taux désiré qui baisse avec le prix, la distance au point (au-delà de 500 m) et les débordements récents du point.
- Les équipes de pré-collecte d'une zone diminuent sous le seuil de rentabilité et augmentent au-delà de 1,5 fois.
- Un point plein déborde : l'excédent part en dépôt sauvage.
- Les camions suivent les tournées du plan ; une panne dure 1 à 3 jours ; un camion de réserve reprend la tournée s'il en reste un.
- Une part des dépôts sauvages disparaît chaque jour hors Laabal (brûlage, récupération informelle, ruissellement).
- La brigade Laabal résorbe chaque jour sa capacité de dépôts sauvages, les zones les plus touchées d'abord.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Limites

Résultats estimés. Les intervalles P10–P90 décrivent la dispersion des simulations sous les hypothèses retenues.

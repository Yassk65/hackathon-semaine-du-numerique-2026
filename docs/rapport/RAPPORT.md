# Gestion des déchets de Ouagadougou

## Synthèse

Sur 90 jours, le scénario « Référence » atteint une collecte simulée moyenne de **63 377 t**. L’écart entre « Hausse des abonnements (prix réduit) » et « Crise combinée (répétition jury) » atteint **19 189 t** sur la période.

## Démarche

Placement des points et calcul des tournées, puis simulation multi-acteurs sur 90 jours.

## Paramètres clés à vérifier

| Scénario | Population | Budget mensuel (FCFA) | Saison |
|---|---:|---:|---|
| Référence | 2 700 000 | 450 000 000 | Sèche |
| Panne de camions (-30 %) | 2 700 000 | 450 000 000 | Sèche |
| Saison des pluies | 2 700 000 | 450 000 000 | Pluies |
| Nouveau quartier (exemple) | 2 700 000 | 450 000 000 | Sèche |
| Budget réduit (-25 %) | 2 700 000 | 337 500 000 | Sèche |
| Hausse des abonnements (prix réduit) | 2 700 000 | 450 000 000 | Sèche |
| Crise combinée (répétition jury) | 2 700 000 | 450 000 000 | Pluies |

## Comparaison des scénarios

| Scénario | Collecte planifiée (t/j) | Couverture | Collecte simulée totale (t), moyenne [P10–P90] |
|---|---:|---:|---:|
| Référence | 611,1 | 93,9 % | 63 377 [62 838–63 880] |
| Panne de camions (-30 %) | 538,7 | 93,9 % | 44 194 [43 581–44 909] |
| Saison des pluies | 603,9 | 92,1 % | 63 376 [62 839–63 880] |
| Nouveau quartier (exemple) | 613,8 | 93,5 % | 63 376 [62 835–63 881] |
| Budget réduit (-25 %) | 611,2 | 94,0 % | 63 377 [62 838–63 881] |
| Hausse des abonnements (prix réduit) | 757,3 | 87,4 % | 63 381 [62 841–63 886] |
| Crise combinée (répétition jury) | 482,1 | 91,7 % | 44 192 [43 578–44 907] |

![Stock journalier](figures/stocks.svg)

![Collecte](figures/collecte.svg)

## Référence

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 27 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 7,98 h / 8 h
- Budget mensuel respecté · OK · 113,5 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 16 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 21,6 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 4 entrées

### Plan de Baskuy

27 points · 290,5 m³/j affectés.

- Jour 1 · benne_tasseuse-02 · 1 arrêt à Baskuy · 3,69 t.
- Jour 1 · benne_tasseuse-03 · 2 arrêts à Baskuy · 7,98 t.
- Jour 1 · benne_tasseuse-04 · 3 arrêts à Baskuy · 14,75 t.
- Jour 1 · benne_tasseuse-05 · 4 arrêts à Baskuy · 14,71 t.
- Jour 1 · benne_tasseuse-06 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-07 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-08 · 1 arrêt à Baskuy · 1,83 t.
- Jour 1 · benne_tasseuse-09 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · ampliroll-02 · 1 arrêt à Baskuy · 1,94 t.
- Jour 1 · ampliroll-07 · 1 arrêt à Baskuy · 4,00 t.
- Jour 2 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-02 · 5 arrêts à Baskuy · 30,12 t.
- Jour 2 · benne_tasseuse-03 · 2 arrêts à Baskuy · 7,99 t.
- Jour 2 · benne_tasseuse-04 · 2 arrêts à Baskuy · 11,81 t.
- Jour 2 · benne_tasseuse-05 · 4 arrêts à Baskuy · 28,00 t.
- Jour 2 · benne_tasseuse-06 · 4 arrêts à Baskuy · 27,17 t.
- Jour 2 · benne_tasseuse-08 · 1 arrêt à Baskuy · 4,00 t.
- Jour 2 · benne_tasseuse-09 · 3 arrêts à Baskuy · 13,48 t.
- Jour 2 · benne_tasseuse-10 · 2 arrêts à Baskuy · 16,00 t.
- Jour 2 · benne_tasseuse-11 · 1 arrêt à Baskuy · 3,99 t.
- Jour 2 · benne_tasseuse-12 · 1 arrêt à Baskuy · 5,54 t.
- Jour 2 · ampliroll-01 · 1 arrêt à Baskuy · 0,43 t.
- Jour 2 · ampliroll-06 · 1 arrêt à Baskuy · 3,00 t.

### Diagnostic

56 point(s) pleins à ≥ 95 % au moment du vidage ; 95,9 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint). ; 4 226 habitants vivent à plus de 1,5 km d'un emplacement accessible

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Panne de camions (-30 %)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 21 utilisés / 21 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 7,95 h / 8 h
- Budget mensuel respecté · OK · 90,3 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 37 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 14,4 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 4 entrées
- Flotte disponible insuffisante (capacité ou temps de travail) · 21 entrées

### Plan de Baskuy

27 points · 290,5 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 1 arrêt à Baskuy · 3,69 t.
- Jour 1 · benne_tasseuse-04 · 4 arrêts à Baskuy · 23,98 t.
- Jour 1 · benne_tasseuse-05 · 4 arrêts à Baskuy · 14,21 t.
- Jour 1 · benne_tasseuse-06 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-07 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-11 · 2 arrêts à Baskuy · 6,33 t.
- Jour 1 · benne_tasseuse-13 · 2 arrêts à Baskuy · 6,75 t.
- Jour 1 · ampliroll-02 · 1 arrêt à Baskuy · 1,94 t.
- Jour 2 · benne_tasseuse-01 · 3 arrêts à Baskuy · 15,99 t.
- Jour 2 · benne_tasseuse-02 · 5 arrêts à Baskuy · 30,12 t.
- Jour 2 · benne_tasseuse-03 · 1 arrêt à Baskuy · 4,00 t.
- Jour 2 · benne_tasseuse-04 · 2 arrêts à Baskuy · 11,81 t.
- Jour 2 · benne_tasseuse-05 · 4 arrêts à Baskuy · 28,00 t.
- Jour 2 · benne_tasseuse-06 · 4 arrêts à Baskuy · 22,17 t.
- Jour 2 · benne_tasseuse-09 · 3 arrêts à Baskuy · 15,99 t.
- Jour 2 · benne_tasseuse-10 · 2 arrêts à Baskuy · 16,00 t.
- Jour 2 · benne_tasseuse-12 · 1 arrêt à Baskuy · 5,54 t.
- Jour 2 · ampliroll-03 · 2 arrêts à Baskuy · 9,48 t.
- Jour 2 · ampliroll-07 · 1 arrêt à Baskuy · 0,43 t.

### Diagnostic

−9 camions (21/30 disponibles) = −231 t/jour de capacité de collecte (≈ 25,7 t par camion et par jour dans ce plan) ; Les 21 camions disponibles sont tous engagés : chaque nouvelle panne (taux 3 %/jour) laisse une tournée non assurée ; 72 t/jour ne peuvent pas être enlevées (21 points touchés)

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Saison des pluies

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 30 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 7,99 h / 8 h
- Budget mensuel respecté · OK · 117,4 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 36 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 17,2 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 4 entrées
- Flotte disponible insuffisante (capacité ou temps de travail) · 20 entrées

### Plan de Baskuy

27 points · 329,3 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-02 · 1 arrêt à Baskuy · 3,99 t.
- Jour 1 · benne_tasseuse-03 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-04 · 3 arrêts à Baskuy · 19,99 t.
- Jour 1 · benne_tasseuse-05 · 2 arrêts à Baskuy · 11,97 t.
- Jour 1 · benne_tasseuse-06 · 4 arrêts à Baskuy · 17,61 t.
- Jour 1 · benne_tasseuse-07 · 3 arrêts à Baskuy · 15,86 t.
- Jour 1 · benne_tasseuse-08 · 3 arrêts à Baskuy · 15,79 t.
- Jour 1 · benne_tasseuse-09 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-10 · 4 arrêts à Baskuy · 23,72 t.
- Jour 1 · benne_tasseuse-11 · 2 arrêts à Baskuy · 11,78 t.
- Jour 1 · benne_tasseuse-13 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-15 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · ampliroll-01 · 1 arrêt à Baskuy · 3,52 t.
- Jour 1 · ampliroll-03 · 1 arrêt à Baskuy · 1,95 t.
- Jour 1 · ampliroll-06 · 1 arrêt à Baskuy · 0,20 t.
- Jour 1 · ampliroll-07 · 1 arrêt à Baskuy · 0,75 t.
- Jour 2 · benne_tasseuse-01 · 1 arrêt à Baskuy · 5,05 t.
- Jour 2 · benne_tasseuse-02 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-04 · 2 arrêts à Baskuy · 11,97 t.
- Jour 2 · benne_tasseuse-05 · 3 arrêts à Baskuy · 15,93 t.
- Jour 2 · benne_tasseuse-06 · 2 arrêts à Baskuy · 11,69 t.
- Jour 2 · benne_tasseuse-07 · 3 arrêts à Baskuy · 15,79 t.
- Jour 2 · benne_tasseuse-09 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-14 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-19 · 1 arrêt à Baskuy · 2,75 t.
- Jour 2 · ampliroll-01 · 2 arrêts à Baskuy · 9,13 t.

### Diagnostic

Les 30 camions disponibles sont tous engagés : chaque nouvelle panne (taux 3 %/jour) laisse une tournée non assurée ; 85 t/jour ne peuvent pas être enlevées (20 points touchés) ; 72 point(s) pleins à ≥ 95 % au moment du vidage ; 144,4 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint).

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Nouveau quartier (exemple)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 27 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 7,97 h / 8 h
- Budget mensuel respecté · OK · 115,0 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 18 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 21,2 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 13 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 5 entrées

### Plan de Baskuy

27 points · 291,6 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 2 arrêts à Baskuy · 7,97 t.
- Jour 1 · benne_tasseuse-02 · 2 arrêts à Baskuy · 11,99 t.
- Jour 1 · benne_tasseuse-03 · 2 arrêts à Baskuy · 12,00 t.
- Jour 1 · benne_tasseuse-04 · 1 arrêt à Baskuy · 3,26 t.
- Jour 1 · benne_tasseuse-05 · 5 arrêts à Baskuy · 31,85 t.
- Jour 1 · benne_tasseuse-06 · 2 arrêts à Baskuy · 9,05 t.
- Jour 1 · benne_tasseuse-08 · 2 arrêts à Baskuy · 11,47 t.
- Jour 1 · benne_tasseuse-09 · 1 arrêt à Baskuy · 5,95 t.
- Jour 1 · ampliroll-02 · 1 arrêt à Baskuy · 1,22 t.
- Jour 1 · ampliroll-03 · 1 arrêt à Baskuy · 2,72 t.
- Jour 2 · benne_tasseuse-01 · 2 arrêts à Baskuy · 11,81 t.
- Jour 2 · benne_tasseuse-02 · 4 arrêts à Baskuy · 23,95 t.
- Jour 2 · benne_tasseuse-03 · 1 arrêt à Baskuy · 3,99 t.
- Jour 2 · benne_tasseuse-04 · 4 arrêts à Baskuy · 29,83 t.
- Jour 2 · benne_tasseuse-05 · 4 arrêts à Baskuy · 19,61 t.
- Jour 2 · benne_tasseuse-08 · 3 arrêts à Baskuy · 12,43 t.
- Jour 2 · benne_tasseuse-09 · 2 arrêts à Baskuy · 14,23 t.
- Jour 2 · benne_tasseuse-10 · 1 arrêt à Baskuy · 3,97 t.
- Jour 2 · benne_tasseuse-12 · 2 arrêts à Baskuy · 11,44 t.
- Jour 2 · benne_tasseuse-13 · 1 arrêt à Baskuy · 1,49 t.
- Jour 2 · ampliroll-01 · 1 arrêt à Baskuy · 3,05 t.

### Diagnostic

59 point(s) pleins à ≥ 95 % au moment du vidage ; 102,9 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint). ; 5 813 habitants vivent à plus de 1,5 km d'un emplacement accessible ; 25 0 habitants ajoutés ; 17 460 rattachés à un point, 7 539 non servis

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Budget réduit (-25 %)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 27 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 7,99 h / 8 h
- Budget mensuel respecté · OK · 115,5 M / 337,5 M FCFA
- Tous les besoins servis · Écart · 16 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 23,6 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 4 entrées

### Plan de Baskuy

27 points · 292,3 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-03 · 1 arrêt à Baskuy · 4,00 t.
- Jour 1 · benne_tasseuse-04 · 3 arrêts à Baskuy · 12,36 t.
- Jour 1 · benne_tasseuse-05 · 3 arrêts à Baskuy · 24,00 t.
- Jour 1 · benne_tasseuse-06 · 2 arrêts à Baskuy · 10,97 t.
- Jour 1 · benne_tasseuse-09 · 2 arrêts à Baskuy · 11,97 t.
- Jour 1 · ampliroll-02 · 1 arrêt à Baskuy · 0,48 t.
- Jour 1 · ampliroll-06 · 1 arrêt à Baskuy · 2,26 t.
- Jour 1 · ampliroll-07 · 2 arrêts à Baskuy · 9,83 t.
- Jour 2 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-02 · 4 arrêts à Baskuy · 19,95 t.
- Jour 2 · benne_tasseuse-03 · 4 arrêts à Baskuy · 23,99 t.
- Jour 2 · benne_tasseuse-04 · 3 arrêts à Baskuy · 10,81 t.
- Jour 2 · benne_tasseuse-05 · 3 arrêts à Baskuy · 24,00 t.
- Jour 2 · benne_tasseuse-06 · 3 arrêts à Baskuy · 15,88 t.
- Jour 2 · benne_tasseuse-07 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-08 · 4 arrêts à Baskuy · 18,85 t.
- Jour 2 · benne_tasseuse-09 · 3 arrêts à Baskuy · 15,48 t.
- Jour 2 · benne_tasseuse-12 · 1 arrêt à Baskuy · 2,30 t.
- Jour 2 · benne_tasseuse-17 · 1 arrêt à Baskuy · 2,75 t.

### Diagnostic

55 point(s) pleins à ≥ 95 % au moment du vidage ; 95,5 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint). ; 4 226 habitants vivent à plus de 1,5 km d'un emplacement accessible

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Hausse des abonnements (prix réduit)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 30 utilisés / 30 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 8,00 h / 8 h
- Budget mensuel respecté · OK · 133,4 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 22 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 25,0 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 12 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 4 entrées
- Flotte disponible insuffisante (capacité ou temps de travail) · 6 entrées

### Plan de Baskuy

27 points · 374,1 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-02 · 2 arrêts à Baskuy · 7,93 t.
- Jour 1 · benne_tasseuse-03 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-04 · 4 arrêts à Baskuy · 19,59 t.
- Jour 1 · benne_tasseuse-05 · 3 arrêts à Baskuy · 24,00 t.
- Jour 1 · benne_tasseuse-06 · 3 arrêts à Baskuy · 14,43 t.
- Jour 1 · benne_tasseuse-08 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-09 · 4 arrêts à Baskuy · 19,94 t.
- Jour 1 · benne_tasseuse-10 · 2 arrêts à Baskuy · 11,98 t.
- Jour 1 · benne_tasseuse-14 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · ampliroll-04 · 1 arrêt à Baskuy · 3,40 t.
- Jour 2 · benne_tasseuse-01 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-02 · 4 arrêts à Baskuy · 22,91 t.
- Jour 2 · benne_tasseuse-03 · 4 arrêts à Baskuy · 16,29 t.
- Jour 2 · benne_tasseuse-04 · 7 arrêts à Baskuy · 39,27 t.
- Jour 2 · benne_tasseuse-05 · 2 arrêts à Baskuy · 11,89 t.
- Jour 2 · benne_tasseuse-06 · 4 arrêts à Baskuy · 32,00 t.
- Jour 2 · benne_tasseuse-07 · 2 arrêts à Baskuy · 7,91 t.
- Jour 2 · benne_tasseuse-08 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-09 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-10 · 1 arrêt à Baskuy · 2,93 t.
- Jour 2 · benne_tasseuse-12 · 1 arrêt à Baskuy · 0,81 t.
- Jour 2 · benne_tasseuse-13 · 1 arrêt à Baskuy · 8,00 t.

### Diagnostic

Les 30 camions disponibles sont tous engagés : chaque nouvelle panne (taux 3 %/jour) laisse une tournée non assurée ; 24 t/jour ne peuvent pas être enlevées (6 points touchés) : la capacité ou le temps de travail de la flotte est dépassé ; 98 point(s) pleins à ≥ 95 % au moment du vidage ; 276,1 m³/jour de pré-collecte sans place (nombre maximal de 150 points atteint).

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Crise combinée (répétition jury)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 100 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 21 utilisés / 21 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 7,98 h / 8 h
- Budget mensuel respecté · OK · 83,7 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 67 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 24,1 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 13 entrées
- Hors de portée des charrettes (aucun emplacement accessible à moins de 1,5 km) · 4 entrées
- Flotte disponible insuffisante (capacité ou temps de travail) · 50 entrées

### Plan de Baskuy

27 points · 331,1 m³/j affectés.

- Jour 1 · benne_tasseuse-01 · 3 arrêts à Baskuy · 20,49 t.
- Jour 1 · benne_tasseuse-02 · 2 arrêts à Baskuy · 11,97 t.
- Jour 1 · benne_tasseuse-03 · 4 arrêts à Baskuy · 18,84 t.
- Jour 1 · benne_tasseuse-04 · 3 arrêts à Baskuy · 18,75 t.
- Jour 1 · benne_tasseuse-05 · 1 arrêt à Baskuy · 3,72 t.
- Jour 1 · benne_tasseuse-06 · 4 arrêts à Baskuy · 23,93 t.
- Jour 1 · benne_tasseuse-09 · 1 arrêt à Baskuy · 8,00 t.
- Jour 1 · benne_tasseuse-10 · 2 arrêts à Baskuy · 11,96 t.
- Jour 1 · benne_tasseuse-12 · 1 arrêt à Baskuy · 5,20 t.
- Jour 1 · benne_tasseuse-14 · 2 arrêts à Baskuy · 11,64 t.
- Jour 2 · benne_tasseuse-01 · 1 arrêt à Baskuy · 2,20 t.
- Jour 2 · benne_tasseuse-03 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · benne_tasseuse-04 · 2 arrêts à Baskuy · 12,00 t.
- Jour 2 · benne_tasseuse-05 · 2 arrêts à Baskuy · 14,17 t.
- Jour 2 · benne_tasseuse-06 · 7 arrêts à Baskuy · 30,66 t.
- Jour 2 · benne_tasseuse-07 · 2 arrêts à Baskuy · 7,95 t.
- Jour 2 · benne_tasseuse-08 · 3 arrêts à Baskuy · 24,00 t.
- Jour 2 · benne_tasseuse-09 · 2 arrêts à Baskuy · 7,98 t.
- Jour 2 · benne_tasseuse-10 · 2 arrêts à Baskuy · 7,46 t.
- Jour 2 · benne_tasseuse-11 · 1 arrêt à Baskuy · 8,00 t.
- Jour 2 · ampliroll-04 · 1 arrêt à Baskuy · 8,00 t.

### Diagnostic

−9 camions (21/30 disponibles) = −207 t/jour de capacité de collecte (≈ 23,0 t par camion et par jour dans ce plan) ; 210 t/jour ne peuvent pas être enlevées (50 points touchés) ; Les 21 camions disponibles sont tous engagés : chaque nouvelle panne (taux 3 %/jour) laisse une tournée non assurée

### Hypothèses

- Ménages agrégés par voisinage d'un point de regroupement ; production selon la population, un facteur socio-économique par zone (moyenne de la ville inchangée), la saison et les périodes festives.
- L'abonnement tend vers un taux désiré : prix, distance au point (au-delà de 500 m), régularité observée (débordements, retards de pré-collecte) et taux d'abonnement du voisinage.
- Un abonné dont la pré-collecte a trop de retard jette une part de ses déchets ; un non-abonné apporte une part au point s'il est proche et non saturé, sinon jette (plus souvent loin du point, sans surveillance, près d'un dépotoir laissé au-delà du délai critique).
- Pré-collecteurs : charrettes, tricycles, camionnettes ; point plein ou fermé → points voisins avec perte de capacité ; plus de place → une part déversée, le reste attend le lendemain.
- Chaque dépotoir est suivi : apparition, signalement (citoyen, agent, capteur), vérification Laabal, validation, enlèvement. Fausses alertes, pièges et doublons occupent des visites mais ne mobilisent jamais de camion : la vérification passe avant.
- Mairie : pannes aléatoires (1 à 4 jours) et maintenance préventive ; camion en panne → réserve, location, puis réaffectation aux camions qui ont de la place ; capacité libre → points en alerte et dépotoirs validés par priorité sanitaire (écoles, marchés, centres de santé d'OpenStreetMap).
- Réoptimisation : à chaque événement structurant (panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire), les passages du jour sont réaffectés par une heuristique gloutonne ; le plan complet (OR-Tools) se recalcule depuis le tableau de bord.
- Budget : au-delà du seuil d'alerte (dépenses cumulées / budget au prorata), seules les urgences reçoivent des passages en plus.
- Pluies : capacité des camions réduite si le plan a été calculé par temps sec, points en bas-fond inaccessibles (collecte reportée), une part des dépôts entraînée vers les caniveaux.
- Toutes les valeurs numériques sont des paramètres provisoires (params/base.yaml), à confirmer avec la mairie.

## Limites

Résultats estimés. Les intervalles P10–P90 décrivent la dispersion des simulations sous les hypothèses retenues.

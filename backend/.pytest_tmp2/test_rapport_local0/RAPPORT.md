# Gestion des déchets de Ouagadougou

## Synthèse

Sur 10 jours, le scénario « Référence Ouagadougou (hypothèses de départ) » atteint une collecte simulée moyenne de **929 t**.

## Démarche

Placement des points et calcul des tournées, puis simulation multi-acteurs sur 10 jours.

## Paramètres clés à vérifier

| Scénario | Population | Budget mensuel (FCFA) | Saison |
|---|---:|---:|---|
| Référence Ouagadougou (hypothèses de départ) | 30 000 | 450 000 000 | Sèche |

## Comparaison des scénarios

| Scénario | Collecte planifiée (t/j) | Couverture | Collecte simulée totale (t), moyenne [P10–P90] |
|---|---:|---:|---:|
| Référence Ouagadougou (hypothèses de départ) | 6,7 | 93,1 % | 929 [871–986] |

![Stock journalier](figures/stocks.svg)

![Collecte](figures/collecte.svg)

## Référence Ouagadougou (hypothèses de départ)

### Contrôles de cohérence

- Capacité des points respectée · OK · remplissage max 40 %
- Capacité des camions respectée · OK · aucune charge à bord au-delà de la capacité
- Aucun camion en panne affecté · OK · 1 utilisés / 4 disponibles
- Aucun tronçon fermé emprunté · OK · 0 tronçon(s) fermé(s)
- Durée de travail respectée · OK · max 1,90 h / 8 h
- Budget mensuel respecté · OK · 1,8 M / 450,0 M FCFA
- Tous les besoins servis · Écart · 3 besoin(s) non servi(s), voir la liste
- Temps de calcul < 30 s · OK · 1,6 s

### Besoins non servis par raison

- Capacité des points de regroupement insuffisante dans la zone (nombre maximal de points atteint) · 3 entrées

### Plan de Baskuy

1 points · 5,5 m³/j affectés.

- Jour 2 · ampliroll-01 · 1 arrêt à Baskuy · 4,36 t.

### Diagnostic

−26 camions (4/30 disponibles) = −174 t/jour de capacité de collecte (≈ 6,7 t par camion et par jour dans ce plan) ; 0 point(s) pleins à ≥ 95 % au moment du vidage ; 1,2 m³/jour de pré-collecte sans place (nombre maximal de 8 points atteint).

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

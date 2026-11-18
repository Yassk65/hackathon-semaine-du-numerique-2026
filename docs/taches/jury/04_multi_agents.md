# Rendre la simulation multi-acteurs lisible

Travailler dans « Hackathon semaine numerique », sur le tableau de bord municipal dans `apps/dashboard` et son API dans `backend`. La PWA terrain déployée sur Render est un service distinct.

Le jury doit pouvoir suivre une journée et expliquer comment une décision de la mairie modifie le service aux ménages.

## Travail demandé

Examiner SimulationPage.tsx, EvenementsSimulation.tsx, apiSimulation.lancer et backend/app/sim. L’écran appelle POST /api/simulation avec un identifiant de plan. Il existe aussi backend/app/simulation_mesa. Identifier quel moteur produit chaque mesure et éviter de mélanger des résultats provenant de deux exécutions.

Présenter le jour sélectionné avec les déchets produits par les ménages, acheminés par les pré-collecteurs, les vérifications de Laabal, les enlèvements et les dépenses de la mairie. Ajouter lecture, pause et pas de temps. Alimenter la chronologie et la carte avec les états du même calcul. Étendre sa sortie si une mesure manque. Placer distributions statistiques, exports et hypothèses en second niveau. Comparer avec la même graine, la même durée et les mêmes conditions initiales.

## Critère de livraison

Sur un cas déterministe, vérifier le bilan matière, l’ordre vérification puis enlèvement et l’effet daté de la pluie et d’un nouveau quartier. Le jury distingue le jour courant, les décisions prises et leurs conséquences. Vérifier aussi le chemin sans plan initial.

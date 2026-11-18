# Tester une panne pendant une tournée

Travailler dans « Hackathon semaine numerique », sur le tableau de bord municipal dans `apps/dashboard` et son API dans `backend`. La PWA terrain déployée sur Render est un service distinct.

Depuis la tournée choisie, le jury immobilise un camion et observe l’effet sur les arrêts restants.

## Travail demandé

Partir de CarteOperationnelle.tsx, usePlanCarte.ts, LectureTournee.tsx, PanneauEvenements.tsx et backend/app/plan. Transmettre au test de panne le camion, le jour et l’arrêt atteint. Conserver une référence immuable, figer les arrêts déjà servis, retirer le véhicule de la suite et recalculer les affectations. Si le moteur sait uniquement refaire toute la journée, étendre le contrat et le tester avant de promettre une panne en cours de route.

Afficher les arrêts réaffectés avec leur nouveau camion et les arrêts non desservis avec leur raison. Comparer distance, délai et coût sur le même périmètre. Gérer erreur réseau, calcul en cours, demandes successives et retour à la référence.

## Critère de livraison

Immobiliser le camion après son deuxième arrêt. Les deux arrêts accomplis restent acquis. Chaque arrêt restant est affecté une seule fois ou reçoit un motif. Répéter avec zéro camion disponible et sur téléphone.

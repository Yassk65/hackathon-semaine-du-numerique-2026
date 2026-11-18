# Tournées de collecte et coûts

Travailler dans « Hackathon semaine numerique », sur le tableau de bord municipal dans `apps/dashboard` et son API dans `backend`. La PWA terrain déployée sur Render est un service distinct.

Le jury doit pouvoir répondre à trois questions en ouvrant Tournées de collecte. Quels camions sortent aujourd’hui, où passent-ils et que reste-t-il à desservir ?

## Travail demandé

Partir de CarteOperationnelle.tsx, PanneauTournees.tsx, LectureTournee.tsx et backend/app/plan/calcul.py. Faire sélectionner un jour, puis une tournée. Sur la carte, distinguer le garage, les arrêts numérotés et la décharge. Dans le panneau inférieur, afficher la tournée sélectionnée et ses horaires. Regrouper les autres par véhicule et par jour, avec recherche. Identifier séparément véhicules uniques, sorties et arrêts. Conserver une liste utilisable quand la carte ne charge pas.

Décomposer le coût moyen quotidien retourné par l’API en équipages et kilomètres. Montrer périmètre, nombre de jours et tarifs de params/base.yaml. Distinguer frais des tournées, coûts du simulateur et investissement des points de regroupement. Vérifier sur un petit cas calculable à la main et sur le plan réel si un véhicule faisant plusieurs sorties est facturé plusieurs fois le même jour. Ne modifier un tarif qu’avec sa source. Vérifier le cas zéro tonne et le coût par tonne.

## Critère de livraison

Une personne sélectionne un camion et retrouve les mêmes arrêts sur la carte et la liste. Elle peut expliquer le total en FCFA à partir du détail. Tester à 390 px et sur grand écran.

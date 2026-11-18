# Direction frontend pour la remise de minuit

Travailler sur le tableau de bord municipal déjà raccordé à l’API, dans `apps/dashboard`. Priorité au parcours que le jury verra en premier : ouvrir une tournée, sélectionner un camion, simuler une panne et lire ses conséquences.

## Tournées et panne

Prendre Routific comme référence de composition. Garder le vert municipal, les noms des secteurs de Ouagadougou et les composants existants. Sur ordinateur, laisser la carte occuper la majorité de l’écran. Au clic sur un camion, mettre sa tournée en évidence et atténuer les autres. Dans un volet repliable, afficher le prochain arrêt puis les suivants dans l’ordre. Sur téléphone, ouvrir la même liste depuis un bouton « Arrêts ».

Placer « Simuler une panne » dans la fiche du camion sélectionné. Garder le secteur et le zoom pendant le recalcul. Montrer d’abord les arrêts affectés et leur nouvelle desserte. Pour un résultat disponible uniquement à la journée, écrire « Recalcul du plan du jour ». Réserver les horaires de reprise et les minutes de retard aux valeurs effectivement retournées par le moteur.

[Captures de Routific](https://help.routific.com/en/articles/26-timeline-list-and-map-views-in-routific) · [Exemple de modification d’une tournée](https://help.routific.com/en/articles/20-how-to-make-changes-to-your-routes)

## Simulation

Si le parcours de panne est prêt, consacrer le temps restant à la première vue de « Simuler la collecte ». Afficher le plan choisi, l’horizon et une action principale « Lancer la simulation ». À la fin, faire ressortir les tonnes collectées et les dépôts en attente de vérification avec leur période. Placer les résultats détaillés après cette lecture initiale.

## Vérification avant l’envoi

Réserver les cinq dernières minutes à une démonstration depuis le navigateur : choisir un camion, retrouver un arrêt sur la carte, déclencher la panne et lire le résultat de l’API. Vérifier que le bouton de recalcul reste accessible sur téléphone et que la version destinée au jury s’ouvre depuis le lien partagé.

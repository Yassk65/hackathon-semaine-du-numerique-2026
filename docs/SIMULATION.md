# Moteur de simulation et d'optimisation : correspondance avec la spécification

> **Deux moteurs coexistent.**
> - **Moteur multi-acteurs Mesa** (`backend/app/simulation_mesa/`, route `POST /api/simulations/run`, page **Comparer des scénarios**) : six agents Mesa explicites — `MenageGroupAgent`, `PreCollecteurAgent`, `PointRegroupementAgent`, `CamionAgent`, `BrigadeLaabalAgent`, `MairieAgent` — un pas par jour, graine fixe, événements datés (panne, pluies, nouveau quartier, coupe budgétaire / flotte réduite), KPI journaliers et cumulés avec moyenne et P10–P90 sur N répétitions, volumes non servis avec motif, export GeoJSON avec origine, **bilan matière contrôlé chaque jour**. Entrées : points du dernier plan de référence de l'arrondissement (origine `estimee`) ou, sans plan, un jeu factice de Baskuy (origine `synthetique`). Tests : `backend/tests/test_simulation_mesa.py`.
> - **Simulateur vectorisé** décrit ci-dessous (`backend/app/sim/`) : toujours utilisé par l'arbitrage NSGA-II, le rapport de gestion et la répétition jury, jusqu'à la bascule complète.

Code :
- `backend/app/sim/modele.py` : agents et journée ;
- `backend/app/sim/depotoirs.py` : cycle de vie des dépotoirs ;
- `backend/app/sim/executer.py` : tirages, KPI, export GeoJSON.

Paramètres : `params/base.yaml`, section `simulation` (documentée dans `params/SCHEMA.md`). Toutes les valeurs sont provisoires, à confirmer avec la mairie.

**Principes :**
- **Pas journalier.** Chaque journée commence par l'application des événements datés.
- **Graine fixe.** On compare deux scénarios **à aléas identiques**.
- **Tirages.** Plusieurs tirages donnent la moyenne et la bande P10–P90.
- **Rapidité.** 90 jours × 5 tirages sur toute la ville se calculent en environ 2 à 3 s.

## 1. Agents

| Spécification | Implémentation |
|---|---|
| 1.1 Ménages : production modulée (taille, niveau socio-économique, saisons, fêtes) | **Agrégats par voisinage** d'un point de regroupement, ce que la spec autorise (« îlot »). Production : population × kg/hab/j × facteur socio-économique par zone (moyenne de la ville conservée) × pluies × périodes festives. |
| 1.1 Abonnement : tarif, régularité, proximité, incitation communautaire | Le taux tend chaque jour vers un taux désiré qui dépend de quatre facteurs : le prix (moins l'aide éventuelle), la distance au point, l'**irrégularité observée** (débordements récents du point, retard de pré-collecte) et le **taux du voisinage**. |
| 1.1 Choix d'évacuation | **Abonné** : remise au pré-collecteur ; au-delà du retard toléré, une part part en dépôt sauvage. **Non-abonné** : apport volontaire si le point est proche, ouvert et pas en alerte, sinon dépôt sauvage. La probabilité de dépôt sauvage augmente avec la distance, l'absence de surveillance et la proximité d'un dépotoir laissé à l'abandon. |
| 1.2 Pré-collecteurs : capacité par véhicule | Parc mixte de charrettes, tricycles et camionnettes (capacité × rotations). Les effectifs suivent la rentabilité. |
| 1.2 Point plein ou inaccessible | Essai des **points voisins** (détour avec perte de capacité). Sans place, une part est déversée et le reste attend le lendemain. |
| 1.3 Laabal : priorisation des alertes | File priorisée selon la gravité (volume), les **lieux sensibles réels** (écoles, marchés, centres de santé OpenStreetMap à moins de 150 m) et la fiabilité de la source (citoyen, agent, capteur). |
| 1.3 Vérification sur place | Visite, estimation du volume (avec erreur), puis trois issues : validation, fausse alerte classée, ou piège signalé (zone marquée à risque, surveillance renforcée). Les petits dépotoirs validés sont nettoyés à la main ; les gros demandent un camion. |
| 1.4 Mairie : flotte et maintenance | Pannes aléatoires (1 à 4 jours, coût de réparation), maintenance préventive échelonnée, camions de réserve, location. |
| 1.4 Budget | Coûts cumulés par poste. Au-delà du **seuil d'alerte** (dépenses / budget au prorata), la mairie passe en **mode économie** : passages supplémentaires réservés aux urgences. |
| 1.4 Fréquences dynamiques | Passages supplémentaires sur les points en alerte (≥ 80 %) et pour les dépotoirs validés, avec la capacité libre de la flotte. |

## 2. Paramètres configurables

| Spécification | Paramètres |
|---|---|
| 2.1 Population, nouveaux quartiers | `population.*` ; événement `nouveau_quartier` (polygone, population, desserte routière, point déjà présent ou non) |
| 2.2 Couverture, élasticités | `abonnement.*` ; `simulation.menages.*` (régularité, incitation, apport volontaire, surveillance) |
| 2.3 Flotte, fréquences, points, sites finaux | `flotte.*`, `frequences.*`, `points_regroupement.*`, `simulation.points.*`, `simulation.mairie.*`, `flotte.decharges` |
| 2.4 Budget, coûts unitaires | `budget.mensuel_fcfa`, coûts au km et par jour des camions, `cout_traitement_t_fcfa`, `cout_reparation_fcfa`, coûts de la brigade |

## 3. Événements dynamiques

Ils sont injectés depuis la page **Simulation, onglet Analyse multi-scénarios, bloc « Événements datés »**, ou par l'API dans le champ `evenements`.

| Spécification | Réponse du modèle |
|---|---|
| Signalements piégés ou erronés | **Doublons** et **coordonnées aberrantes** écartés automatiquement. Les autres sont **vérifiés avant tout camion** : KPI « équipages évités » ; zone d'un piège marquée à risque. |
| Pannes de camions | Événement `panne` : N camions immobilisés pendant D jours. Les tournées passent à la réserve, puis à la location, puis sont réaffectées aux camions qui ont de la place, par priorité. |
| Saison des pluies | Événement `pluies` (début, fin) ou scénario « saison des pluies ». Trois effets : la capacité des camions baisse si le plan a été calculé par temps sec ; les points en bas-fond ou sur piste deviennent inaccessibles (collecte reportée, zones exportées) ; une part des dépôts est entraînée vers les **caniveaux**. |
| Dépotoirs spontanés | Chaque dépotoir est suivi individuellement. Une fois validé, il devient une tâche prioritaire. Au-delà du délai critique, il **prolifère** : il attire d'autres dépôts. |
| Nouveaux quartiers | Le quartier entre aussitôt dans la simulation. Un **point de regroupement est proposé** au centre et ouvre après le délai d'implantation ; une réoptimisation est déclenchée. |

## 4. Optimisation et sorties

- **4.1 Recalcul automatique.** Chaque événement structurant déclenche une **réoptimisation des passages du jour** et une entrée au journal : panne, pluies, nouveau quartier, pic de saturation, dépotoir prioritaire.
  - Méthode : heuristique gloutonne par priorité, qui joue sur la capacité restante, la priorité sanitaire, le budget et la distance des voyages.
  - Le **plan complet** (OR-Tools : CVRP avec capacités, voyages multiples, stabilité) se recalcule depuis la carte en moins de 30 s. Une simulation ne relance pas OR-Tools chaque jour.
- **4.2 GeoJSON ouvert.** `POST /api/simulation/geojson`, avec un paramètre `jour` facultatif, ou le bouton « Exporter en GeoJSON ». Coordonnées EPSG:4326, superposables à OSM et à Open Buildings. Couches :
  - `points_regroupement` : remplissage et statut ;
  - `depotoirs` : détecté, signalé, vérifié, en évacuation, résorbé, avec les jours de chaque étape ;
  - `tournees` : lignes par camion ;
  - `secteurs` : y compris les nouveaux quartiers, avec leurs indicateurs ;
  - `zones_intemperies`.
- **4.3 KPI**, avec intervalles P10–P90 :

| KPI | Définition |
|---|---|
| Taux de résorption | Dépotoirs validés intégralement évacués, en nombre et en volume |
| Coûts d'exploitation | Cumul ; coût par tonne, par km, par habitant et par mois ; détail par poste (équipes, carburant, traitement, réparations, brigade, location, aide) |
| Temps moyen d'intervention | Validation → évacuation ; signalement → évacuation |
| Utilisation du budget | Part consommée sur la période ; rythme de dépense (7 derniers jours) ; projection mensuelle ; reliquat ou dépassement ; jours en mode économie |

## Limites honnêtes

- Les comportements (abonnement, dépôt sauvage) suivent des **hypothèses chiffrées provisoires**. Il faudra les caler sur des observations de terrain : la calibration bayésienne (IA 8.4) est prévue pour cela.
- La localisation des nouveaux dépotoirs est tirée autour des points (100 à 600 m). Ce n'est pas une prédiction au mètre près.
- Les points inondables sont tirés au hasard selon une part paramétrée, faute de carte des bas-fonds. Une telle carte les remplacerait directement.
- L'arbitrage NSGA-II relance la simulation complète, ce qui prend environ 9 s pour toute la ville, contre environ 3 s avec l'ancien modèle, plus simple.

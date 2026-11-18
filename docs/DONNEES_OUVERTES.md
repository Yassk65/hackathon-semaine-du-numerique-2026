# Données ouvertes d’assainissement de Ouagadougou

Depuis le dossier `backend`, lancer `python -m app.export` avec l’environnement du projet. La commande prend le dernier plan du scénario **référence** enregistré dans la base (ou `--plan <id>` ; s’il n’y a aucun plan, elle le calcule sans l’enregistrer), recalcule la demande sur les mêmes mailles, **valide** le jeu puis l’écrit dans `data/open`. Si la validation échoue, rien n’est écrit. `--signalements-seuls` reproduit l’ancien export (signalements et brouillon OSM).

| Fichier | Géométrie | Contenu | Origine |
|---|---|---|---|
| `signalements_verifies.geojson` | point | Observations de terrain confirmées par la brigade Laabal, avec le nombre de signalements rattachés (fusionnés) | terrain |
| `signalements_synthetiques.geojson` | point | Données fictives de démonstration, tous statuts confondus | synthétique |
| `points_regroupement.geojson` | point | Points proposés : zone, population desservie, m³/j, capacité, remplissage, fréquence et jour de vidage, statut (nouveau, proposé, existant) | estimée |
| `tournees.geojson` | ligne | Une tournée par camion et par jour, tracée sur le réseau OSM : points visités, voyages à la décharge, km, durée, charge, coût | estimée |
| `besoins_non_servis.geojson` | point | Ce que le plan ne peut pas servir, avec la raison (portée des charrettes, capacité, camions…) | estimée |
| `demande_mailles.geojson` | polygone | Mailles de 300 m : population estimée, production m³/j, nombre de bâtiments et surface bâtie Open Buildings, méthode | estimée |
| `arrondissements.geojson` | polygone | Zones et indicateurs : population, bâtiments, production, points, collecte planifiée, population non servie | estimée |
| `export_osm_a_examiner.osm` | — | Brouillon JOSM des seuls signalements vérifiés, identifiants négatifs, `upload="never"` | terrain |
| `datapackage.json` | — | Description [Frictionless](https://specs.frictionlessdata.io/data-package/) : ressources, schéma des champs avec unités, licences, sources | — |
| `LISEZMOI.md` | — | Contenu, provenance, limites, licence | — |

Par l’API (préfixe `/api/export`) : chaque fichier sous son nom, `jeu_ouvert.zip` pour l’ensemble, `datapackage.json` et `inventaire` (effectifs + résultat de la validation). Le tableau de bord propose le téléchargement du zip dans le panneau du plan.

## Validation automatique

Avant écriture (commande) ou téléchargement (API), chaque fichier est contrôlé : FeatureCollection, type de géométrie attendu, coordonnées dans la commune, champs requis, origine connue (`terrain`, `synthetique`, `estimee`), métadonnées de licence et d’attribution, effectifs identiques à ceux de `datapackage.json`, et **aucun champ interdit** (appareil, équipe, agent, photo, empreinte, chemin, commentaire, motif).

## Lire un signalement

Chaque point contient sa longitude et sa latitude en degrés WGS84, arrondies à cinq décimales. Cet arrondi ne garantit pas la précision du relevé GPS.

| Propriété | Signification |
|---|---|
| `id` | Identifiant du signalement |
| `date` | Jour de capture en UTC, au format AAAA-MM-JJ |
| `type_depot` | Catégorie du dépôt observé |
| `volume` | Catégorie de volume, par exemple sac ou charrette |
| `volume_m3` | Volume estimé en mètres cubes |
| `statut` | État courant du dossier |
| `origine` | Terrain ou synthétique |
| `confirme_le` | Jour UTC de la dernière confirmation Laabal enregistrée, nul sinon |
| `signalements_rattaches` | Nombre de doublons fusionnés dans ce dossier par la brigade |

## Ce que ces données ne sont pas

- La population par maille est une **estimation** : la population provisoire (`population.total`) est répartie selon la surface bâtie Google Open Buildings (bâtiments de confiance ≥ 0,70, poids plafonné à 600 m² pour limiter l’effet des grands bâtiments non résidentiels). Ce n’est pas un recensement.
- Les **arrondissements** sont une grille **synthétique** tant que des limites vérifiées ne sont pas fournies dans `data/zone/arrondissements.geojson` : aucune limite ouverte n’existe, OSM ne les contient pas.
- Le plan (points, tournées, non-servis) dépend de paramètres **provisoires** à confirmer avec la mairie.

## Confidentialité et licences

L’export écarte les identifiants d’appareils, noms d’équipes, commentaires libres, motifs des décisions, heures précises, photos, chemins et empreintes de photos. Ces informations peuvent identifier des personnes ou relier les observations à un appareil.

La licence proposée pour la base est **ODbL-1.0** (imposée aux dérivés d’OpenStreetMap), **à confirmer avec les détenteurs des droits avant diffusion**. Attributions : © contributeurs OpenStreetMap (ODbL) ; Google Open Buildings v3 (CC BY 4.0 ou ODbL au choix). Changer la mention dans la commande ne confère aucun droit supplémentaire.

## Relecture du brouillon OSM

1. Ouvrir le fichier dans JOSM et comparer chaque point avec les objets OSM existants.
2. Vérifier sur le terrain l’existence, la position et la nature actuelle du dépôt.
3. Examiner les tags sur le wiki OSM. Le marqueur de clé principale reste interne au code en attendant ce choix.
4. Discuter du jeu et du schéma de tags avec la communauté OSM du Burkina Faso. Vérifier les droits et suivre les règles d’import OSM avant toute contribution.
5. **Jamais de versement automatique.** Le fichier est destiné à la relecture et porte l’attribut JOSM `upload="never"`.

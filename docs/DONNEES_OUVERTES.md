# Données ouvertes d’assainissement de Ouagadougou

Depuis le dossier `backend`, lancer `python -m app.export` avec l’environnement du projet. La commande lit la base de développement et écrit trois fichiers dans `data/open`. Utiliser `--sortie` pour changer de dossier et `--licence CC-BY-4.0` pour changer la mention de licence des GeoJSON.

| Fichier | Sélection et usage |
|---|---|
| `signalements_verifies.geojson` | Observations de terrain actuellement confirmées par la brigade Laabal. Les dossiers fusionnés sont exclus pour éviter le double comptage. |
| `signalements_synthetiques.geojson` | Données fictives de démonstration, tous statuts confondus. |
| `export_osm_a_examiner.osm` | Brouillon JOSM reprenant uniquement les points du fichier vérifié, avec des identifiants locaux négatifs. |

Le routeur FastAPI utilise le préfixe `/api/export`. Une fois monté, les deux GeoJSON sont téléchargeables sous leur nom de fichier et le XML sous `osm_a_examiner.osm`.

## Lire un point GeoJSON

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
| `confirme_le` | Jour UTC de la dernière confirmation Laabal enregistrée. Valeur nulle en l’absence de confirmation documentée. |

Les métadonnées précisent le titre, l’attribution, la licence proposée, l’origine du jeu, la date de génération, l’effectif et l’avertissement. Un fichier vérifié vide signifie qu’aucun dossier de terrain ne remplissait les conditions lors de sa génération.

## Confidentialité et licences

L’export écarte les identifiants d’appareils, noms d’équipes, commentaires libres, motifs des décisions, heures précises, photos, chemins et empreintes de photos. Ces informations peuvent identifier des personnes ou relier les observations à un appareil. Les observations estimées sont exclues des deux jeux.

La licence proposée pour les signalements est ODbL-1.0, **à confirmer avec les détenteurs des droits avant diffusion**. Changer la mention dans la commande ne confère aucun droit supplémentaire. Les données cartographiques OpenStreetMap relèvent de l’ODbL avec attribution aux contributeurs. Pour Open Buildings, vérifier la licence de la version utilisée et consigner la source, la version et l’attribution dans la documentation de l’instantané.

## Relecture du brouillon OSM

1. Ouvrir le fichier dans JOSM et comparer chaque point avec les objets OSM existants.
2. Vérifier sur le terrain l’existence, la position et la nature actuelle du dépôt.
3. Examiner les tags sur le wiki OSM. Le marqueur de clé principale reste interne au code en attendant ce choix.
4. Discuter du jeu et du schéma de tags avec la communauté OSM du Burkina Faso. Vérifier les droits et suivre les règles d’import OSM avant toute contribution.
5. **Jamais de versement automatique.** Le fichier est destiné à la relecture et porte l’attribut JOSM `upload="never"`.

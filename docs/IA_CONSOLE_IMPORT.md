# IA : console d'événements et import intelligent

Les deux fonctions marchent **hors ligne**, avec des règles locales en français. **Claude** (`claude-opus-5-5`, sortie structurée en JSON Schema) les affine quand une clé est configurée :

```powershell
$env:ANTHROPIC_API_KEY = "<votre clé>"   # avant de lancer la plateforme (demo.ps1)
```

L'interface indique toujours qui a interprété : « Claude » ou « Règles locales (hors ligne) ».
- Pour couper Claude : `$env:OUAGA_IA_LLM = "0"`.
- En cas de refus du modèle, le repli serveur (`fallbacks: "default"`) relance la requête sur un autre modèle.
- Si Claude reste indisponible (réseau, quota, réponse non conforme), les règles locales prennent le relais. La raison s'affiche.

## 1. Console d'événements en langage naturel

**Où :** page Simuler la collecte, bloc « Événements datés », champ « Console IA ».

**Comment ça marche :**
1. On tape un texte libre, par exemple : « Il pleut très fort sur Tampouy, le camion #3 est en panne et 50 m³ de déchets sont signalés près du marché de Cissin ».
2. Ce texte devient des **actions typées**, au format de la spécification : `weather_impact`, `incidents`, `waste_signals`. Elles sont visibles sous « Actions structurées (JSON) ».
3. Les actions deviennent ensuite des **événements exécutables** par le moteur.
4. **Aperçu, puis confirmation** : « L'IA a détecté 3 perturbations. Confirmer l'injection dans la simulation ? ». Rien n'est appliqué sans clic.

**Résolution des noms**, sans service distant :

| Dans le texte | Résolution |
|---|---|
| Un quartier ou un secteur (Tampouy, Gounghin…) | Zone du plan, via le point de regroupement le plus proche (quartiers OSM, `data/snapshots/quartiers_*.geojson`) |
| « camion #3 » ou « CAM-03 » | Troisième camion de la flotte (`benne_tasseuse-03`) |
| « marché de Cissin » | Coordonnées du marché dans OSM |
| « près du marché », sans nom | Le marché le plus proche du lieu cité, avec un avertissement |

**Ce que le moteur exécute :**
- **Pluie localisée** : les points inondables de la zone sont inaccessibles et la vitesse des camions est réduite.
- **Panne d'un camion précis.**
- **Dépotoir signalé** : il entre dans la file de vérification Laabal. **Jamais de camion sans vérification**, priorité si un lieu sensible est proche.
- **Nouveau quartier** et **afflux de signalements.**

Ce qui n'est pas compris est **affiché, jamais inventé**. Par exemple, « secteur 15 » est introuvable dans les données : la pluie est alors appliquée à toute la ville, et c'est signalé.

API : `POST /api/ia/console` `{texte, plan_id?, jour?, jours?}`. Elle renvoie un aperçu et n'écrit rien.

## 2. Import intelligent d'un jeu de données inconnu

**Où :** page Terrain, « Import intelligent ». Rôles autorisés : Brigade Laabal, Mairie, Administration.

**Formats acceptés :**
- **CSV** : tout séparateur, encodage UTF-8 ou Windows.
- **Excel** : la plus grande feuille est lue.
- **GeoJSON / JSON** : y compris une liste imbriquée ou des objets aplatis.
- **Shapefile** : une archive `.zip`. Un `.shp` seul donne les géométries sans les attributs.

**Étapes du traitement :**
1. **Profil des colonnes** : type, exemples, plages de valeurs.
2. **Association au schéma canonique**, par deux méthodes :
   - des synonymes (`lat`, `latitude`, `GPS`, `coordonnees`, `poids_tonnes`, `vol_m3`, `nom_quartier`…), **vérifiés par les valeurs** : une latitude de Ouagadougou est vers 12,4 ;
   - Claude, quand il est disponible.

   Le tableau « Colonnes reconnues » donne la méthode et la confiance de chaque association.
3. **Type de données reconnu** : signalements de dépotoirs, points de regroupement (capacité) ou zones de collecte (population ou polygones). Un fichier mixte est aussi reconnu, quand une colonne indique le type de chaque ligne.
4. **Normalisation** :
   - coordonnées en colonnes séparées, en texte (« 12.37, -1.52 », WKT, degrés-minutes-secondes), **inversées** ou en **UTM 30N** ;
   - kg → t → m³ ;
   - dates en tout format.
5. **Géocodage approximatif** quand les coordonnées manquent : quartier, marché, école, zone du plan. La position est marquée géocodée et passe « à vérifier ».
6. **Intégration** :
   - **Signalements** : ils passent par **le même circuit que la PWA** (contrôles, pièges, doublons, file Laabal).
   - **Points de regroupement** : ils sont gardés comme points existants au prochain « Recalculer ».
   - **Zones** : elles sont enregistrées.
7. **Rapport** : une phrase de synthèse (« Données ingérées avec succès : 120 points de regroupement et 45 zones de collecte reconnus et intégrés. »), des chiffres clés, les anomalies ligne par ligne et les avertissements.

Un fichier vide, cassé ou piégé donne un rapport « illisible » : **rien n'est modifié**, et le simulateur comme la carte continuent.

**API :**
- `POST /api/import/intelligent?nom=<fichier>&appliquer=true|false`, avec le corps brut du fichier. `appliquer=false` donne un aperçu sans rien intégrer.
- `GET /api/import/intelligent/donnees` : renvoie les données importées.
- `POST /api/import/intelligent/vider` : retire les points et zones importés (rôles Mairie et Administration).

## Limites honnêtes

- **Positions géocodées** : elles ne sont précises qu'au quartier près (environ 800 m) ou au lieu près (environ 150 m), et elles sont toujours marquées comme telles.
- **Secteurs numérotés** : les anciens « secteurs 1 à 55 » ne figurent pas dans OpenStreetMap. Ils ne sont reconnus que si le jeu de données les relie à un nom.
- **Capacité des points importés** : elle est enregistrée, mais le planificateur applique encore une capacité uniforme (`points_regroupement.capacite_m3`).

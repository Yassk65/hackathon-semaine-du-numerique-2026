# Tâche Codex : données ouvertes et périmètre réel de la commune

> Brief autonome, à lire en entier avant de commencer.
> **Une autre IA (Claude) travaille EN MÊME TEMPS dans ce même dossier**, sur d'autres fichiers.
> Respecte strictement la liste des fichiers autorisés (§5). Aucune commande git.

---

## 1. Contexte

Projet de hackathon « Assainissement de Ouaga ». C'est un outil libre d'aide à la décision pour la gestion des déchets de Ouagadougou :
- une PWA de signalement des dépotoirs sauvages ;
- une vérification par la brigade Laabal ;
- un plan de collecte (points de regroupement et tournées) ;
- une simulation multi-acteurs.

À lire avant de coder :
- [`PLAN.md`](../../PLAN.md) : principes, en particulier « origine de chaque donnée » et « règle OSM ».
- [`docs/CONTRAT_PWA_API.md`](../CONTRAT_PWA_API.md) : format GeoJSON d'un signalement (§3), statuts (§5), **schéma SQLite (§9)**.
- [`backend/app/db.py`](../../backend/app/db.py) : schéma réel de la base.
- [`backend/app/ingest/service.py`](../../backend/app/ingest/service.py) : circuit d'ingestion et contrôles.
- [`backend/app/geo/zone.py`](../../backend/app/geo/zone.py) : la fonction `perimetre(params)` renvoie le contour de la commune.

L'énoncé du hackathon exige deux livrables qui n'existent pas encore :
- « Jeu de signalements en GeoJSON, sous licence ouverte » ;
- « La première carte ouverte des dépotoirs de Ouaga, versée dans OpenStreetMap ». Le plan précise : **un export à examiner, jamais de téléversement automatique**.

Environnement :
- Windows ; Python 3.13 dans `backend/.venv` (dépendances déjà installées).
- Lancer les commandes depuis `backend/` :
  - tests : `.venv/Scripts/python -m pytest -q` (50 tests verts au départ) ;
  - linter : `.venv/Scripts/python -m ruff check app tests`.
- Code, commentaires, messages et noms en **français**, comme le reste du dépôt. Pydantic v2, FastAPI, SQLite (`sqlite3`, `row_factory = Row`).

---

## 2. Partie A : contrôle « hors périmètre » sur le vrai contour

Aujourd'hui, `Ingesteur._recevoir` rejette avec le motif `HORS_PERIMETRE` à partir de la seule **bbox** (`dans_bbox`). Or la commune n'est pas un rectangle.

À faire :
1. Dans `Ingesteur.__init__`, charger **une seule fois** le contour avec `perimetre(params)` (fonction de `app.geo.zone`). Le préparer avec `shapely.prepared.prep` pour des tests rapides.
2. Dans `_recevoir` :
   - garder la bbox comme filtre rapide ;
   - si le point est dans la bbox mais **hors du contour**, rejeter aussi avec `HORS_PERIMETRE`, avec un message explicite (« hors du contour de la commune ») ;
   - si `perimetre` renvoie l'origine `synthetique` (aucun contour disponible, il retombe alors sur la bbox), le comportement reste celui d'aujourd'hui.
3. Ajouter **un paramètre facultatif** `perimetre=None` au constructeur. Il sert à injecter une géométrie dans les tests. **Ne modifie pas `app/main.py`** : les valeurs par défaut doivent suffire.
4. Tests à ajouter dans `backend/tests/test_perimetre.py` :
   - un point dans la bbox mais hors d'un contour injecté (un triangle, par exemple) donne 201, statut `rejete`, motif `HORS_PERIMETRE` ;
   - un point dans le contour donne `a_verifier` ;
   - tous les tests existants, y compris `tests/test_contrat.py::test_tous_les_pieges`, restent verts.

---

## 3. Partie B : exports de données ouvertes

Crée un paquet `backend/app/export/` contenant `__init__.py`, `ouvert.py` et `__main__.py`.

### B1. `signalements_verifies.geojson`

Contenu :
- les signalements au statut `confirme` et d'origine `terrain` ;
- pas les synthétiques, qui ont leur propre fichier ;
- pas les `fusionne`, pour qu'un dépotoir ne compte qu'une fois.

C'est une FeatureCollection. La géométrie est un Point, arrondi à **5 décimales** (environ 1 m).

Propriétés **autorisées et seulement elles** : `id`, `date` (date seule, `AAAA-MM-JJ`, issue de `cree_le`), `type_depot`, `volume`, `volume_m3`, `statut`, `origine`, `confirme_le` (date de la décision Laabal la plus récente, prise dans la table `decisions`).

**Confidentialité, non négociable :**
- ne jamais exporter `appareil`, `equipe`, `commentaire`, `photo_sha256`, ni aucun chemin de photo ;
- ne jamais exporter un signalement non confirmé.

Il faut aussi un objet `metadata` en tête de fichier :
- `titre` ;
- `licence` (par défaut `"ODbL-1.0"`, voir B4) ;
- `attribution` ;
- `genere_le` ;
- `nombre` ;
- `origine` ;
- `avertissement`, qui précise que les données sont vérifiées par la brigade Laabal à la date indiquée et que la situation évolue.

### B2. `signalements_synthetiques.geojson`

Même format, mais avec tous les signalements d'origine `synthetique`, quel que soit leur statut. La metadata dit clairement qu'il s'agit de **données fictives de démonstration**.

### B3. `export_osm_a_examiner.osm`

C'est un fichier OSM XML (`<osm version="0.6" generator="...">`) **à ouvrir dans JOSM pour relecture humaine**. Il ne doit jamais être téléversé par du code :
- aucun appel réseau ;
- aucune dépendance à l'API OSM.

Un nœud par signalement de B1. Les identifiants sont négatifs (`id="-1"`, `-2`, …), comme le veut le format JOSM pour les nouveaux objets.

Pour les tags, ne les invente pas. Mets-les dans un dictionnaire `TAGS_OSM` en haut du module, avec ce commentaire : « à valider sur le wiki OSM et avec la communauté OSM du Burkina avant tout versement ». Le dictionnaire contient au minimum :
- `fixme=à vérifier sur le terrain avant versement` ;
- `source=survey` ;
- `note` (type et volume en français, date de confirmation) ;
- une clé principale laissée en placeholder clairement marqué. Liste en commentaire les options trouvées sur le wiki, sans en choisir une.

Échappe correctement le XML : utilise `xml.etree.ElementTree`, pas de concaténation de chaînes.

### B4. Licences

La licence par défaut des signalements vérifiés est `ODbL-1.0`, compatible avec un futur versement dans OSM. Elle doit pouvoir être changée par un argument (`--licence CC-BY-4.0`) et reste marquée « à confirmer ». Documente ce choix dans B6.

### B5. CLI et routes

**CLI** : `python -m app.export [--sortie ../data/open] [--licence ODbL-1.0]`. Elle écrit les 3 fichiers à partir de la base de dev (`app.db.connecter()`) et affiche le nombre d'éléments de chaque fichier.

**Routes** : crée `backend/app/api/exports.py` avec `router = APIRouter(prefix="/api/export")` et trois routes GET :
- `/signalements_verifies.geojson` (média `application/geo+json`) ;
- `/signalements_synthetiques.geojson` (média `application/geo+json`) ;
- `/osm_a_examiner.osm` (média `application/xml`, en-tête `Content-Disposition: attachment`).

Elles récupèrent la connexion par `request.app.state.cx`.

**Ne modifie PAS `app/main.py`.** Claude montera le routeur ensuite, avec une ligne : `app.include_router(exports.router)`. Pour tes tests, monte-le toi-même dans le test.

### B6. Documentation

Écris `docs/DONNEES_OUVERTES.md`, qui explique :
- le contenu de chaque fichier ;
- le dictionnaire des champs ;
- **ce qui est exclu et pourquoi** (vie privée) ;
- les licences : OSM en ODbL ; Open Buildings, avec sa licence à vérifier et à noter ; signalements en ODbL, à confirmer ;
- la **procédure OSM** :
  - relecture dans JOSM ;
  - vérification sur le terrain ;
  - choix des tags sur le wiki ;
  - discussion avec la communauté OSM du Burkina ;
  - respect des règles d'import OSM ;
  - et, en gras : jamais de versement automatique.

### B7. Tests

Écris `backend/tests/test_export.py`. Il doit utiliser une base temporaire (`db.connecter(tmp_path / "x.sqlite")`), y insérer des lignes directement, et vérifier que :
- seuls les signalements `confirme` + `terrain` sont dans le fichier vérifié, et les synthétiques dans l'autre ;
- **aucune clé interdite** n'apparaît, ni dans les propriétés ni nulle part dans le texte JSON (testé sur les valeurs d'`appareil` et d'`equipe` insérées) ;
- les coordonnées sont arrondies à 5 décimales et la date au format `AAAA-MM-JJ` ;
- le `.osm` se relit avec `ElementTree`, contient des identifiants négatifs, le tag `fixme`, et échappe bien un commentaire contenant `<&>"` (même si les commentaires ne sont pas exportés, teste l'échappement sur `note`) ;
- les 3 routes répondent 200 avec le bon type de média (crée une app FastAPI de test et monte `exports.router`, avec `app.state.cx` renseigné).

---

## 4. Critères de fin

- [ ] `.venv/Scripts/python -m pytest -q` : tout est vert (les 50 existants et les nouveaux).
- [ ] `.venv/Scripts/python -m ruff check app tests` : aucune erreur.
- [ ] `.venv/Scripts/python -m app.export` écrit les 3 fichiers dans `data/open/` à partir de la base de dev, sans erreur.
- [ ] Un court compte rendu à la fin : fichiers créés ou modifiés, décisions à valider (licence, tags OSM), et ce qui n'a pas été fait.

---

## 5. Fichiers autorisés, et seulement eux

| Action | Fichiers |
|---|---|
| Modifier | `backend/app/ingest/service.py` |
| Créer | `backend/app/export/__init__.py`, `backend/app/export/ouvert.py`, `backend/app/export/__main__.py` |
| Créer | `backend/app/api/exports.py` |
| Créer | `backend/tests/test_perimetre.py`, `backend/tests/test_export.py` |
| Créer | `docs/DONNEES_OUVERTES.md` |
| Écrire (généré) | `data/open/*.geojson`, `data/open/*.osm` |

**Interdit** :
- tout autre fichier, notamment `backend/app/main.py`, `backend/app/plan/`, `backend/app/sim/`, `backend/app/ai/`, `backend/app/params/`, `params/`, `apps/`, `README.md` et `pyproject.toml` ;
- toute commande git (commit, branch, checkout, stash, reset) ;
- toute installation de paquet ;
- tout appel réseau.

Si une de ces interdictions bloque, arrête-toi et explique pourquoi dans ton compte rendu, au lieu de la contourner.

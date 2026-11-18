# Tâche Codex n°2 : prédiction des dépôts sauvages (IA 8.1) et générateur du rapport

> Brief autonome, à lire en entier avant de commencer.
> **Claude travaille EN MÊME TEMPS dans ce dossier**, sur la couche IA 8.5 (diagnostic et arbitrage), la simulation, le planificateur et le tableau de bord.
> Respecte strictement la liste des fichiers autorisés (§6). Aucune commande git, aucune installation, aucun accès réseau.
> Merci pour la tâche n°1 (exports) : elle est relue, validée, et le routeur sera monté par Claude.

---

## 1. Contexte

Lis d'abord [`PLAN.md`](../../PLAN.md), en particulier la §8.1 et le principe 7 : « L'IA assiste, elle ne décide pas. Chaque modèle a un repli déterministe, explique ce qu'il produit, et ses sorties sont étiquetées `estimée` ».

Le jury veut de l'IA **honnête**. Un modèle entraîné sur des données qui ne disent rien serait un mauvais point devant lui. Le cœur de la tâche est donc :
- la **chaîne complète** (variables, entraînement, validation, explication, inférence) ;
- un **rapport de validation qui dit la vérité**, y compris « pas assez de données ».

Ce qui existe et que tu peux **lire et appeler, sans le modifier** :

| Besoin | Où |
|---|---|
| Paramètres validés | `from app.params.loader import charger` ; `charger()` ou `charger("crise_jury")` |
| Réseau routier OSM (en cache) | `from app.plan.calcul import reseau` ; `r = reseau()`. Tableaux `r.lon`, `r.lat`, `r.u`, `r.v`, `r.longueur_m`, `r.revetement` (0 = revêtu, 1 = non revêtu) et `r.classe` (codes `app.geo.reseau.CLASSES`) |
| Contour de la commune, zones | `from app.geo.zone import perimetre, arrondissements` |
| Demande par maille de 300 m | `from app.plan.demande import estimer` ; `estimer(params, r, per, zones)` renvoie une `Demande` avec `lon`, `lat`, `population`, `volume_m3_j`, `volume_precollecte_m3_j`, `zone` |
| Dernier plan calculé (points de regroupement, besoins non servis) | `from app.plan.calcul import dernier` ; `dernier(cx)` (dict, ou None) |
| Base SQLite | `from app import db` ; `cx = db.connecter()` (table `signalements` : `lon`, `lat`, `cree_le`, `statut`, `origine`, `volume_m3`) |
| Lieux sensibles OSM | `data/snapshots/lieux_*.geojson` (marchés, écoles, santé, décharges, `landuse=landfill`) |
| Projection métrique locale | `from app.geo.util import ProjectionLocale` |

Environnement :
- Windows ; Python 3.13 dans `backend/.venv`. **lightgbm 4.7, scikit-learn 1.9, numpy, scipy, shapely sont déjà installés.**
- `shap` et `h3` ne sont **pas** installés, et ne doivent pas l'être. Pour les contributions par variable, utilise `pred_contrib=True` de LightGBM : ce sont des valeurs SHAP exactes pour les arbres.
- Commandes depuis `backend/` :
  - tests : `.venv/Scripts/python -m pytest -q` (56 verts au départ, sans compter ceux que Claude ajoute en parallèle) ;
  - linter : `.venv/Scripts/python -m ruff check app tests`.
- Code, commentaires et noms en **français**.

---

## 2. Partie A : module `backend/app/ai/prediction.py`

**Objectif.** Pour chaque maille de demande (300 m, celles de `estimer`), prédire :
- la **probabilité qu'un dépôt sauvage y apparaisse** dans les 30 prochains jours ;
- le **volume attendu** de dépôts sauvages, en m³/jour.

Ces sorties alimenteront plus tard la demande anticipée du placement des points. C'est Claude qui fera ce branchement : **ne touche pas** à `app/plan/`.

### A1. Variables, par maille

Toutes sont calculées par des fonctions pures et testables :
- densité de population estimée (hab/km²) ;
- longueur de voirie résidentielle et part non revêtue dans la maille et son voisinage (rayon de 500 m) ;
- distance à la voie revêtue la plus proche ;
- distance au point de regroupement le plus proche du dernier plan (valeur haute si aucun plan), et indicateur « maille non servie » (zone listée dans `non_servis` du plan) ;
- distances au marché, à l'école et à la décharge OSM les plus proches, et nombre de lieux sensibles à moins de 500 m ;
- **historique des signalements** (non rejetés) : nombre dans la maille et dans un rayon de 500 m, sur 7 jours et sur 30 jours avant la date de référence ;
- saison (0 sèche, 1 pluies), lue dans les paramètres.

### A2. Étiquettes et découpages

- Étiquette : la maille a reçu au moins un signalement non rejeté dans les 30 jours **après** la date de référence. Pour le volume : somme des `volume_m3` sur la période, divisée par 30.
- Construire plusieurs dates de référence glissantes (par exemple tous les 7 jours) pour obtenir des exemples. Une variable ne doit **jamais** voir l'avenir : teste-le.
- Validation :
  - **temporelle** : entraînement sur les dates anciennes, test sur les plus récentes ;
  - **spatiale** : validation croisée par blocs de 1,5 km.
- **Référence obligatoire** : un modèle « densité seule », qui classe les mailles par population. Le rapport compare l'AUC et le score de Brier de LightGBM à cette référence.

### A3. Modèle

- `lightgbm.LGBMClassifier` pour la probabilité, `LGBMRegressor` pour le volume.
- Hyperparamètres modestes et graine fixe (`params.meta.graine`).
- Entraînement en moins de 30 s, **inférence sur toute la ville en moins de 100 ms**. Mesure ces deux temps et écris-les dans le rapport de validation.

### A4. Honnêteté (non négociable)

- Si les signalements disponibles sont majoritairement `origine = synthetique`, le rapport de validation et chaque prédiction portent `"donnees_entrainement": "synthetiques"` et un avertissement explicite.
  - Les synthétiques actuels sont regroupés autour de foyers tirés au hasard, sans lien avec les variables. Un bon AUC sur eux ne prouve rien : **dis-le**.
- Si le nombre de mailles positives est inférieur à `MIN_POSITIFS` (constante en tête du module, par exemple 30) :
  - pas d'entraînement ;
  - le module renvoie le **repli déterministe** : probabilité proportionnelle au score de la référence « densité seule », ramenée entre 0 et 1, avec `"methode": "repli_densite"`.
- Les sorties portent toujours `"origine": "estimee"`.

### A5. API Python publique (signatures à respecter, Claude s'en servira)

```python
def entrainer(params, cx, reseau=None, plan=None) -> dict          # renvoie le rapport de validation (et sauvegarde le modèle)
def predire(params, demande, cx, reseau=None, plan=None) -> dict   # {"proba": np.ndarray, "volume_m3_j": np.ndarray, "methode": str,
                                                                   #  "donnees_entrainement": str, "importance": [...], "origine": "estimee"}
def expliquer(params, demande, indices, cx, ...) -> list[dict]     # top 3 contributions (pred_contrib) par maille demandée
```

- Le modèle et ses métadonnées sont sauvegardés dans `data/cache/modeles/` : `.txt` LightGBM et `.json` (dossier déjà ignoré par git).
- `predire` charge le modèle s'il existe et s'il est compatible (même liste de variables). Sinon, il applique le repli.

### A6. Routeur `backend/app/api/prediction.py`

`router = APIRouter(prefix="/api/ia/prediction")` avec deux routes :
- `POST /entrainer` : renvoie le rapport de validation ;
- `GET /mailles?scenario=` : FeatureCollection des mailles, avec `proba`, `volume_m3_j`, les 3 principales contributions et `origine: "estimee"`. N'expose que les mailles avec une probabilité d'au moins 0,05, pour garder la réponse légère.

Il récupère la connexion par `request.app.state.cx`. **Ne modifie pas `app/main.py`** : Claude montera le routeur. Pour tes tests, crée une app FastAPI de test.

### A7. Fiche du modèle : `docs/IA_PREDICTION.md`

Elle explique :
- ce que prédit le modèle ;
- ses variables ;
- les étiquettes ;
- la validation (chiffres réels du dernier entraînement, référence comprise) ;
- ses limites ;
- le repli ;
- comment le réentraîner quand les vrais signalements de terrain arriveront, et pourquoi il faut au moins quelques centaines de signalements vérifiés.

### A8. Tests : `backend/tests/test_prediction.py`

Ils tournent sans OSM : petite grille, sur le modèle de `tests/test_plan.py` (`grille()`, `params()`). On peut construire une `Demande` à la main. Ils vérifient que :
- les variables ne fuient pas l'avenir (un signalement daté après la référence ne change aucune variable) ;
- le repli s'active sous `MIN_POSITIFS` ;
- sur un jeu **construit pour être apprenable**, LightGBM bat la référence. Par exemple, des étiquettes qui dépendent de la distance au point de regroupement, et pas de la densité ;
- les données synthétiques donnent l'avertissement ;
- l'inférence sur 5 000 mailles prend moins de 100 ms (marge acceptable pour la CI : 300 ms) ;
- les deux routes répondent.

---

## 3. Partie B, si la partie A est finie : générateur du rapport

Le livrable « Rapport : démarche, paramètres, scénarios simulés, résultats et plan de gestion » doit être **régénérable en une commande**.

Crée `backend/app/rapport/` (`__init__.py`, `__main__.py`, `generer.py`). La commande `python -m app.rapport [--scenarios reference,crise_jury,saison_pluies]` :
1. pour chaque scénario :
   - calcule un plan avec `from app.plan.calcul import calculer`, `calculer(params, nom, cx, precedent=...)` (25 s par scénario environ) ;
   - le simule sur 90 jours avec `from app.sim.executer import simuler` ;
2. lance le diagnostic de crise **s'il existe** : `from app.ai.diagnostic import diagnostiquer`. Ce module est en cours chez Claude ; importe-le dans un `try`, et s'il manque, écris « diagnostic indisponible ».
3. écrit `docs/rapport/RAPPORT.md` (en français) avec :
   - démarche ;
   - tableau des paramètres provisoires clés ;
   - tableau comparatif des scénarios (indicateurs du plan et synthèse de simulation, avec P10–P90) ;
   - contrôles de cohérence ;
   - besoins non servis par raison ;
   - limites ;
   - hypothèses ;
   - et un plan de Baskuy résumé : points, tournées, charges ;
4. génère des figures **SVG faites main**, sans matplotlib (pas installé), dans `docs/rapport/figures/` : une courbe de dépôts sauvages par scénario et des barres de collecte. Règles :
   - une seule échelle Y ;
   - lignes de 2 px ;
   - couleurs dans cet ordre : `#2a78d6`, `#eb6834`, `#1baf7a` ;
   - une légende ;
   - texte en gris foncé, pas dans la couleur des séries.

Tests (`backend/tests/test_rapport.py`) : génération sur la petite grille de `tests/test_plan.py`, avec un seul scénario et 10 jours. Le Markdown contient toutes les sections et les SVG sont du XML valide.

---

## 4. Ordre de travail conseillé

A1, puis A2 et A8 au fur et à mesure, puis A3, A4, A5, A6, A7. Ensuite B.

Lance les tests souvent. Si un test existant casse à cause d'un fichier hors de ton périmètre (Claude travaille en parallèle), **ne le corrige pas** : signale-le dans ton compte rendu.

## 5. Critères de fin

- [ ] Tous les tests sont verts. Les tiens au complet ; pour ceux des autres, signale ceux qui cassent sans y toucher.
- [ ] `ruff check app tests` ne signale rien dans **tes** fichiers.
- [ ] `python -m app.ai.prediction` (ajoute un `if __name__ == "__main__"`) entraîne sur la base de dev et affiche le rapport de validation, avec la référence et les temps mesurés.
- [ ] La fiche `docs/IA_PREDICTION.md` est remplie avec les chiffres réels.
- [ ] Un compte rendu final : fichiers créés, chiffres de validation, décisions à valider, ce qui n'a pas été fait.

## 6. Fichiers autorisés, et seulement eux

| Action | Fichiers |
|---|---|
| Créer | `backend/app/ai/prediction.py`, `backend/app/api/prediction.py`, `backend/tests/test_prediction.py`, `docs/IA_PREDICTION.md` |
| Créer (partie B) | `backend/app/rapport/__init__.py`, `backend/app/rapport/__main__.py`, `backend/app/rapport/generer.py`, `backend/tests/test_rapport.py` |
| Écrire (généré) | `data/cache/modeles/*`, `docs/rapport/RAPPORT.md`, `docs/rapport/figures/*.svg` |

**Interdit** :
- tout autre fichier, en particulier `backend/app/main.py`, `backend/app/plan/`, `backend/app/sim/`, `backend/app/ai/diagnostic.py`, `backend/app/ai/arbitrage.py`, `backend/app/ai/candidats.py`, `backend/app/params/`, `params/`, `apps/`, `pyproject.toml`, `README.md` et les fichiers de la tâche n°1 ;
- toute commande git ;
- toute installation de paquet ;
- tout appel réseau.

Si quelque chose bloque, arrête-toi et explique-le au lieu de contourner la règle.

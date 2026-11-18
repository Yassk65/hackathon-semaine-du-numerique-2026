# Tâche Codex n°3 : IA 8.3 (bandit des tournées) et 8.4 (calage de la simulation)

> Brief autonome, à lire en entier avant de commencer.
> **Claude travaille EN MÊME TEMPS** sur le fond de carte hors ligne (`backend/app/geo/`, `apps/dashboard/src/Carte.tsx`, `backend/app/main.py`).
> Respecte strictement la liste des fichiers autorisés (§6). Aucune commande git, aucune installation, aucun accès réseau.

---

## 1. Contexte

Lis [`PLAN.md`](../../PLAN.md), §8.3, §8.4 et le principe 7 : « L'IA assiste, elle ne décide pas ; repli déterministe ; sorties étiquetées `estimée` ».

Ce qui existe déjà (à **lire et appeler**, sans le modifier) :

| Besoin | Où |
|---|---|
| Paramètres | `from app.params.loader import charger` ; `charger("crise_jury", surcharges)` |
| Tournées d'une journée | `from app.plan.tournees import planifier_jour, Visite, camions_disponibles`. Le coût des arcs est calculé dans `_ortools` (`temps × coût_km × vitesse`). |
| Graphe et pénalités | `from app.geo.reseau import Reseau` ; `temps_aretes_s(params)` applique saison, pénalité ×`reseau.penalite_non_revetu_pluies` et fermetures |
| Plan complet | `from app.plan.calcul import calculer, reseau, dernier` (environ 15 s sur Ouaga ; utilise la petite grille des tests pour aller vite) |
| Simulation | `from app.sim.modele import ModeleOuaga, Leviers` ; `from app.sim.executer import simuler` (90 j × 5 tirages en moins de 1 s) |
| Petite grille de test | `tests/test_plan.py` : `grille()`, `params(...)`, `flotte(...)` |
| Paramètres de comportement | `abonnement.sensibilite_prix`, `abonnement.sensibilite_distance`, `abonnement.propension_depot_sauvage`, `abonnement.vitesse_adoption`, `precollecte.seuil_rentabilite_abonnes`, `simulation.resorption_informelle_jour`, tous marqués « calibrable (IA 8.4) » dans `backend/app/params/models.py` |

Environnement :
- Python 3.13, `backend/.venv` : numpy, scipy, **scikit-learn 1.9** (processus gaussien, optimisation bayésienne maison possible), pymoo et lightgbm sont installés.
- Commandes depuis `backend/` : `.venv/Scripts/python -m pytest -q` (79 tests verts au départ) et `.venv/Scripts/python -m ruff check app tests`.
- Code, commentaires et noms en **français**.

---

## 2. Partie A : 8.3, ajustement adaptatif des coûts de tournée (`backend/app/ai/bandit.py`)

**Idée.** Les poids de coût utilisés pour les tournées (pénalité des voies non revêtues en pluies, pénalité aux heures de pointe, et une éventuelle priorité aux points proches de la saturation) ne sont pas les mêmes selon le contexte. Un **bandit contextuel** apprend, **hors ligne contre le simulateur**, quelle combinaison de poids donne le meilleur résultat selon la situation.

À faire :

1. **Contexte**, un vecteur court et normalisé :
   - saison (0 ou 1) ;
   - part de voies non revêtues dans les trajets du plan ;
   - part de la flotte disponible ;
   - taux de remplissage moyen des points ;
   - éventuellement le nombre de tronçons fermés.
2. **Bras** : 6 à 10 combinaisons de poids discrètes et documentées, par exemple `penalite_non_revetu ∈ {1,5 ; 3 ; 5}` × `priorite_saturation ∈ {0 ; 1}`. **Ne modifie pas** `tournees.py`. Un bras s'applique **par des surcharges de paramètres** (`reseau.penalite_non_revetu_pluies`, etc.) passées à `calculer`/`planifier_jour`. Si un poids n'a pas d'équivalent dans les paramètres actuels, écris-le comme proposition dans la fiche (§4) au lieu de toucher au planificateur.
3. **Récompense**, définie à partir d'une simulation courte (`simuler`, horizon de 20 à 30 j, 1 tirage, graine fixe) :
   - tonnage collecté ;
   - moins une pénalité de budget (dépassement rapporté au budget) ;
   - moins une pénalité de débordement (points saturés et dépôts sauvages ajoutés).

   Normalise-la entre 0 et 1 et documente la formule.
4. **Algorithme** : Thompson Sampling linéaire ou LinUCB, **en NumPy**, sans dépendance nouvelle. Graine fixe.
5. **Entraînement hors ligne** : `entrainer(contextes, ...)`. Sur la petite grille de test, ou sur Ouaga avec les scénarios `reference`, `saison_pluies`, `panne_camions`, `crise_jury` et quelques variantes aléatoires. Sauvegarde dans `data/cache/modeles/bandit.json` (ce dossier est ignoré par git).
6. **Exploitation** : `recommander(params, plan) -> {"bras": ..., "surcharges": {...}, "gain_estime": ..., "methode": "bandit" | "repli", "origine": "estimee"}`.
   - Mode **exploitation seulement** : pas d'exploration en direct.
   - **Repli** : les poids de `base.yaml` si aucun modèle n'est entraîné ou si le contexte sort du domaine appris.
7. **Validation honnête** : sur des contextes mis de côté, comparer la récompense du bandit à **la récompense des poids par défaut**, avec moyenne et écart. Si le bandit ne fait pas mieux, le rapport le dit et `recommander` renvoie le repli.

## 3. Partie B : 8.4, calage des paramètres de comportement (`backend/app/ai/calibration.py`)

**Idée.** Les paramètres comportementaux sont provisoires. Le calage cherche les valeurs qui rendent la simulation cohérente avec des **observations**.

À faire :

1. **Observations cibles**, dans un petit fichier `params/observations.yaml` que tu crées, avec pour chaque valeur sa source et son statut :
   - taux d'abonnement constaté ;
   - densité de dépotoirs signalés et confirmés par km² ;
   - éventuellement le tonnage reçu au CTVD.

   Aujourd'hui, ces valeurs n'existent pas : mets des **valeurs provisoires clairement marquées** (`statut: provisoire`, `source: "à mesurer sur le terrain"`).
2. **Modèle de substitution** : un processus gaussien de scikit-learn qui relie les 3 ou 4 paramètres calibrables aux indicateurs simulés. Le plan d'expérience est un hypercube latin d'environ 30 points, évalués avec `simuler` sur un plan fixe.
3. **Optimisation bayésienne** : amélioration espérée sur le modèle de substitution, environ 20 itérations, en minimisant l'écart normalisé aux observations.
4. **Sortie** : `params/calibrated.yaml` (prévu par le plan), avec les valeurs, des **intervalles d'incertitude** (écart-type du modèle ou tirages) et la date. Le fichier n'est **pas** chargé automatiquement par `charger()` : c'est Claude qui fera ce branchement, sur validation. Documente comment l'utiliser comme scénario ou surcharge.
5. **Honnêteté** : si les observations sont provisoires, le fichier produit le dit en tête. Un calage sur des observations inventées ne prouve rien.

## 4. Fiche, routeur et tests

- `docs/IA_BANDIT_CALIBRATION.md` : méthodes, contexte, bras, récompense, résultats réels de validation (avec la référence), limites, et procédure pour réentraîner et recaler quand les données de terrain arriveront.
- **Routeur** `backend/app/api/ia_avancee.py` avec `router = APIRouter(prefix="/api/ia")` :
  - `POST /bandit/entrainer` ;
  - `GET /bandit/recommandation?plan_id=` ;
  - `POST /calibration`.

  Il récupère la connexion par `request.app.state.cx`. **Ne modifie pas `app/main.py`** : Claude montera le routeur.
- **Tests** `backend/tests/test_bandit_calibration.py`, rapides, sur la petite grille, avec des horizons de 10 à 15 j. Ils vérifient :
  - le déterminisme à graine égale ;
  - que le bandit apprend sur un jeu **construit** où un bras est clairement meilleur ;
  - qu'il se replie sans modèle ;
  - que le calage retrouve des paramètres connus quand les observations sont générées par la simulation elle-même (test d'identifiabilité) ;
  - que le YAML produit est valide.

## 5. Critères de fin

- [ ] Tous les tests verts (signale sans y toucher ceux qui cassent hors de ton périmètre) ; `ruff` propre sur tes fichiers.
- [ ] `python -m app.ai.bandit` et `python -m app.ai.calibration` tournent sur la base de dev et affichent leurs résultats de validation.
- [ ] La fiche contient les chiffres réels.
- [ ] Un compte rendu final : fichiers, chiffres, décisions à valider, ce qui n'est pas fait.

## 6. Fichiers autorisés, et seulement eux

| Action | Fichiers |
|---|---|
| Créer | `backend/app/ai/bandit.py`, `backend/app/ai/calibration.py`, `backend/app/api/ia_avancee.py`, `backend/tests/test_bandit_calibration.py`, `docs/IA_BANDIT_CALIBRATION.md`, `params/observations.yaml` |
| Écrire (généré) | `params/calibrated.yaml`, `data/cache/modeles/*` |

**Interdit** :
- tout le reste, notamment `backend/app/main.py`, `backend/app/plan/`, `backend/app/sim/`, `backend/app/geo/`, `backend/app/params/`, `params/base.yaml`, `params/scenarios/`, `apps/`, `pwa/` ;
- git ;
- toute installation ;
- tout appel réseau.

Si quelque chose bloque, arrête-toi et explique-le au lieu de contourner la règle.

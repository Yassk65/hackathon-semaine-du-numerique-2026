# Guide de démo : épreuve en direct et vidéo de 3 min

> Ce qui est demandé : « Le jury injecte des signalements piégés, puis change les paramètres (camions en panne, saison des pluies, nouveau quartier). Le plan doit se recalculer et rester cohérent. »
>
> Ligne de conduite : **montrer, chiffrer, dire les limites**. On ne présente jamais une estimation comme une mesure.

---

## 1. Avant le passage (J-1 et H-30 min)

| Quand | Action | Résultat attendu |
|---|---|---|
| J-1 | `cd backend; .venv\Scripts\python -m pytest -q` | tous les tests verts |
| J-1 | `.\demo.ps1`, puis `cd backend; .venv\Scripts\python ..\data\prepare\repetition_jury.py` | **11/11 étapes réussies** en moins d'une minute |
| H-30 | Fermer les fenêtres, puis `.\demo.ps1 -Reinitialiser` | base propre : synthétiques importés, plan de référence calculé en environ 15 s |
| H-30 | Téléphone : PWA ouverte via le tunnel HTTPS (voir `pwa/README.md`), connexion `agent1` | écran « Mes signalements » |
| H-30 | Tableau de bord sur `http://localhost:5173`, onglet **Carte**, scénario **Référence** | plan affiché, panneau « Événements en direct » vide |
| H-5 | Régénérer les pièges : `cd backend; .venv\Scripts\python -m app.synth` | `tests/fixtures/pieges/pieges.geojson` avec des dates d'aujourd'hui |

⚠️ La répétition modifie la base. Il faut **toujours** relancer `-Reinitialiser` après une répétition.

**Comptes du tableau de bord.** `-Reinitialiser` régénère les mots de passe dans `data/comptes_demo.txt`, fichier local non versionné.

| Compte | Rôle | Usage en démo |
|---|---|---|
| `admin` | Administration | présentateur : tout, plus la page Comptes |
| `mairie` | Mairie | recalcul du plan, événements en direct, compromis |
| `laabal` | Brigade Laabal | décisions de la File Laabal, import GeoJSON |
| `jury` | Lecture | **à donner au jury** pour explorer sans rien casser : tout voir, simuler, lancer le diagnostic et l'arbitrage |

À montrer : connecté en `jury`, les boutons « Recalculer » et « Importer » sont grisés avec le rôle requis, et l'API répond 403 si on force. Les mots de passe sont hachés (scrypt), les sessions sont révocables et la connexion est bloquée après 5 échecs. Le contrat de la PWA et les données ouvertes restent publics.

**Réseau du lieu peu fiable ?**
- Le tableau de bord passe tout seul sur un **fond de carte hors ligne** (routes et contour tirés de notre instantané OSM) si les tuiles en ligne échouent ou tardent plus de 8 s. Il revient au fond en ligne si elles finissent par arriver.
- Pour l'imposer dès le départ : `http://localhost:5173/?horsligne=1`.
- Tout le reste (calculs, simulation, IA, PWA) tourne déjà en local.

Si quelque chose casse en direct :
- **plateforme :** `cd backend; .venv\Scripts\python -m uvicorn app.main:app --port 8000` ;
- **tableau de bord :** `cd apps\dashboard; npm run dev`.

---

## 2. Déroulé de l'épreuve

### Étape 1 : « Le jury injecte des signalements piégés »

- Dans **Carte des dépôts**, choisir **Importer des signalements** puis le fichier GeoJSON.
  - Le bilan s'affiche, par exemple : `rejete 4 · CHAMP_INVALIDE 5 · GEOMETRIE_INVALIDE 1 · VERSION_SCHEMA 1 · a_verifier …`.
  - Un fichier cassé ne fait **pas** planter l'import : il est signalé illisible.
- **Par la PWA :** le jury saisit sur le téléphone, même hors connexion. Le pont transmet en 10 s, et le piège suit **le même circuit**.
- **À montrer ensuite :**
  - **Vérifier les signalements** affiche les motifs de contrôle, dont les doublons probables et les positions imprécises.
  - **Journal :** rejets techniques horodatés.
- **Phrase clé :** « Aucun signalement n'entre dans le plan sans décision humaine : le score trie la file, il ne valide jamais. Un faux plausible reste à vérifier. »
- **Pour enchaîner :** confirmer un dossier dans la File Laabal (motif et équipe obligatoires). Au recalcul suivant, il apparaît **dans une tournée** comme arrêt « dépotoir ».

**Le jury apporte son propre fichier** (CSV, Excel, GeoJSON, Shapefile zippé) : page **Import intelligent**, déposer le
fichier. Rapport en quelques secondes (« Données ingérées avec succès : … »), colonnes reconnues, anomalies ligne par
ligne ; les signalements suivent le même circuit de vérification. Détails : `docs/IA_CONSOLE_IMPORT.md`.

### Étape 2 : « … puis change les paramètres »

Pour une panne simple, ouvrir **Tester une panne**, puis **Simuler la panne de…**.
La flotte disponible s’actualise après le calcul. **Comparer avec la référence** donne les écarts de desserte et de coût.
Pour les autres événements, ouvrir **Options de carte**, puis **Événements en direct**.

| Le jury dit | On fait | Ce qu'on montre ensuite |
|---|---|---|
| « 5 camions en panne » | Flotte, Benne tasseuse, **+** cinq fois | « Aucun camion en panne affecté », 25/25 utilisés |
| « Saison des pluies » | **Saison des pluies** (et éventuellement « fermer les voies non revêtues ») | Diagnostic : trajets +30 % environ, 94 % du réseau non revêtu |
| « Cette route est coupée » | **Fermer une route sur la carte**, puis clic sur la voie : elle passe en rouge | Contrôle « Aucun tronçon fermé emprunté » |
| « Un nouveau quartier ici » | **Dessiner un quartier** : 4 clics, population, « Ajouter » | Polygone orange, point de regroupement et tournée dans le quartier |
| « Budget réduit », « vidage tous les 3 jours » | Volet « Budget, nombre de points, fréquence » | Contrôle « Budget mensuel respecté » |

**Raccourci pour la simulation** : Simuler la collecte → **Console IA**, taper la consigne du jury telle quelle
(« il pleut fort sur Tampouy, le camion 3 est en panne… »), **Interpréter**, vérifier l'aperçu, **Injecter**, **Lancer**.

Ensuite :
1. Attendre la fin du recalcul automatique des tournées.
2. Les **contrôles de cohérence** sont tous verts, sauf « Tous les besoins servis », volontairement rouge : les besoins non servis sont **listés avec leur raison**.
3. La ligne **« Par rapport au plan n°… : X points conservés, Y ajoutés (contour orange) »** montre la stabilité : on ne redessine pas toute la ville pour une panne.
4. Le **Diagnostic de crise** chiffre les causes, par exemple « −5 camions = −99 t/jour de capacité ».
5. **« Chercher des compromis (NSGA-II) »** donne un front de Pareto en environ 9 s (il relance la simulation complète). **« Appliquer le compromis »** recalcule avec les camions loués.

**Phrase clé :** « Le plan reste exécutable quand les moyens manquent : il dit ce qu'il ne peut pas servir, et pourquoi. »

### Étape 3, si on a le temps : simulation et décision

- **Simulation :** lancer, **épingler**, changer les paramètres (par exemple Saison des pluies), relancer. Les deux courbes se comparent **à pannes identiques**, grâce à la même graine.
- **Étude d'intervention :** « à partir de J8, louer 2 camions », pour voir l'écart avec le plan sans intervention.
- **Plan d'arrondissement :** Baskuy, puis **Générer un rapport A4**, le plan imprimable.

---

## 3. Questions pièges : réponses honnêtes

| Question | Réponse |
|---|---|
| « Vos données sont-elles réelles ? » | Le réseau routier, les limites de la commune et les lieux viennent d'**OpenStreetMap**. Les signalements de démo sont **synthétiques, et marqués comme tels partout** (contour violet). Les paramètres sont **provisoires, à confirmer avec la mairie** (badge orange). Les données de terrain arrivent par la PWA. |
| « Où est l'IA ? » | **Diagnostic** déterministe et chiffré. **Arbitrage multi-objectif** NSGA-II sur la simulation. **Candidats par clustering** pour un nouveau quartier. **Prédiction LightGBM** des dépôts : la chaîne est prête, mais elle **se replie sur la densité** tant qu'il n'y a pas assez de signalements vérifiés. On ne fait pas semblant. |
| « Et si le solveur ne trouve pas ? » | Il y a un repli : heuristique gloutonne pour le placement et les tournées. Le plan existe toujours, et les contrôles le vérifient a posteriori. |
| « Temps de calcul ? » | 12 à 18 s pour toute la ville (environ 84 000 nœuds routiers, 150 points, 30 camions). Le contrôle « < 30 s » est affiché à chaque recalcul. |
| « Les photos et la vie privée ? » | Visages, personnes et véhicules sont masqués **sur le téléphone, avant tout stockage**. JPEG réencodé sans EXIF, que le serveur refuse s'il en contient. Le nom de l'agent ne quitte jamais la PWA. |
| « Vous publiez dans OSM ? » | On génère un **export à examiner dans JOSM**, jamais téléversé automatiquement. Le versement passera par une vérification terrain et la communauté OSM du Burkina (`docs/DONNEES_OUVERTES.md`). |
| « Réutilisable ailleurs ? » | Une autre commune fournit son extrait OSM et son `base.yaml` : aucun code à changer. |
| « Pourquoi les heures de passage ? » | Elles supposent une prise de service à 6 h, ce qui est indiqué sur le plan imprimable. |

---

## 4. Vidéo de démonstration (3 min)

Elle s'enregistre sur **une base propre** (`-Reinitialiser`), avec le téléphone filmé ou en recopie d'écran.

| Temps | Écran | Voix off (idée) |
|---|---|---|
| 0:00–0:15 | Carte de Ouaga avec les dépotoirs signalés | « Ouagadougou produit plus de 1 500 t de déchets par jour. Une partie finit en dépôts sauvages. » |
| 0:15–0:45 | **Téléphone en mode avion** : photo, visages masqués, formulaire, « Enregistré » | « L'agent signale sans réseau. La photo est floutée sur le téléphone, rien d'identifiable ne sort. » |
| 0:45–1:05 | Réseau rétabli, synchronisation, **File Laabal**, confirmation, retour au téléphone : « Confirmé » | « Le signalement remonte sans doublon. La brigade Laabal le vérifie, et l'agent voit la décision. » |
| 1:05–1:35 | **Recalculer**, points de regroupement, tournées colorées, **Plan d'arrondissement** de Baskuy | « Le moteur place 150 points et organise les tournées sur le vrai réseau routier, en quelques secondes. Le dépotoir confirmé y est intégré. » |
| 1:35–2:20 | **Événements en direct** : 5 bennes en panne, pluies, route coupée au clic, quartier dessiné, Recalculer, contrôles verts, besoins non servis expliqués | « On change tout en direct. Le plan se recalcule en moins de 20 s, reste cohérent et dit ce qu'il ne peut pas servir. » |
| 2:20–2:45 | **Diagnostic**, **compromis NSGA-II**, « Appliquer » ; **Simulation** épinglée contre la crise | « L'IA explique la crise et propose des compromis chiffrés. La simulation compare les décisions sur 90 jours. » |
| 2:45–3:00 | Exports GeoJSON et OSM, `params/base.yaml`, dépôt GitHub | « Données ouvertes, paramètres documentés, simulateur réutilisable par d'autres communes. » |

Chiffres de référence, issus de la répétition automatique :
- plan de référence : environ 615 t/jour collectées, 150 points, contrôles verts, environ 15 s ;
- crise (5 bennes en panne, pluies, avenue fermée, quartier de 30 000 habitants) : environ 16 s, quartier desservi ;
- arbitrage : une dizaine de compromis en environ 9 s ;
- simulation 90 jours × 5 tirages : environ 2 à 3 s (dépotoirs suivis un par un, KPI, journal ; voir `docs/SIMULATION.md`).

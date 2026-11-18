# Assainissement de Ouaga

Outil libre d'aide à la décision pour la gestion des déchets de Ouagadougou. Il suit le flux
**CAPTURER → SYNCHRONISER → VÉRIFIER → PLANIFIER → SIMULER → DÉCIDER** : signalement hors connexion des
dépotoirs sauvages, vérification par la brigade Laabal, plan de collecte (points de regroupement et
tournées), simulation multi-acteurs et comparaison de scénarios.

> Toutes les valeurs de départ sont **provisoires**, à confirmer avec la mairie. Chaque donnée porte son origine :
> `synthetique`, `estimee` ou `terrain`. Les données synthétiques sont fictives et servent seulement à la démonstration.

- Plan du projet : [PLAN.md](PLAN.md)
- **Contrat PWA ↔ API** : [docs/CONTRAT_PWA_API.md](docs/CONTRAT_PWA_API.md)
- Paramètres documentés : [params/SCHEMA.md](params/SCHEMA.md) (généré à partir de [params/base.yaml](params/base.yaml))

## Rapport de gestion

Le [rapport de gestion de Ouagadougou](docs/rapport/RAPPORT.md) s’ouvre sur une synthèse de la collecte simulée sur 90 jours. Il compare la référence, la crise combinée et la saison des pluies, puis détaille les besoins non servis et les tournées de Baskuy. Le tableau distingue la collecte planifiée par jour de la collecte totale simulée. L’intervalle P10–P90 résume la dispersion des tirages.

Pour régénérer le rapport et ses deux figures SVG, utiliser l’environnement du backend avec le réseau routier local et les dépendances de planification et de simulation. Depuis `backend/` sous Windows :

```powershell
.venv\Scripts\python -m app.rapport
```

Pour limiter la comparaison, ajouter par exemple `--scenarios reference,saison_pluies`. Les identifiants correspondent aux noms des fichiers de [scénarios](params/scenarios). Le générateur écrit le Markdown et les figures dans `docs/rapport/`.

## Démarrer en local (Windows)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,geo,optim,sim,ia]"
.venv\Scripts\python -m app.synth          # données synthétiques et pièges
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Dans un autre terminal :

```powershell
cd apps/dashboard
npm install
npm run dev                                # http://localhost:5173
```

Depuis **Carte des dépôts**, un compte autorisé peut charger le fichier
`data/synthetic/signalements_synthetiques.geojson` avec **Importer des signalements**.
Choisissez un arrondissement ou le filtre **À vérifier**. La carte et la liste montrent les mêmes dossiers.
Un cercle numéroté ouvre le groupe. Un dépôt ouvre sa fiche, d’où la brigade peut accéder à la vérification.

Dans **Tournées de collecte**, choisissez un jour et un camion pour voir ses arrêts.
Dans **Tester une panne**, simulez l’indisponibilité du camion proposé. Le plan se recalcule et
**Comparer avec la référence** affiche les écarts de coût, de charge et de desserte.

| Service | URL |
|---|---|
| API et documentation interactive | http://localhost:8000/docs |
| Tableau de bord | http://localhost:5173 |
| PWA terrain | https://localhost:5174 (voir [apps/terrain/README.md](apps/terrain/README.md)) |

Tout lancer avec Docker : `docker compose up --build`, puis http://localhost:8080.

## Tests

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

Les tests vérifient notamment :
- chaque **piège** de `tests/fixtures/pieges/` (hors périmètre, date future, doublon, vitesse impossible, inondation, champs invalides…) ;
- l'idempotence des envois et le cycle de la photo (EXIF refusé, empreinte SHA-256) ;
- les décisions Laabal ;
- la validité de tous les scénarios ;
- que `SCHEMA.md` et les JSON Schema du contrat sont à jour.

## Commandes utiles

| Commande (dans `backend/`) | Effet |
|---|---|
| `python -m app.params.docs` | Régénère `params/SCHEMA.md` |
| `python -m app.ingest.export_schema` | Régénère `docs/contrat/*.schema.json` |
| `python -m app.synth` | Régénère les données synthétiques et les pièges (dates relatives à maintenant) |
| `python -m app.export` | Génère et valide le [jeu de données ouvert](docs/DONNEES_OUVERTES.md) complet dans `data/open/` (avec `datapackage.json`) |
| `python -m app.ai.prediction` | Évalue la [prédiction à 30 jours](docs/IA_PREDICTION.md) et conserve le repli par densité si les observations sont insuffisantes |
| `pip install -e ".[geo]"` puis `python ../data/prepare/fetch_osm.py` | Instantané OSM : routes, limites, lieux |
| `python ../data/prepare/fetch_open_buildings.py` | Bâtiments Google Open Buildings v3 (tuile `0e3`, ≈ 366 Mo, reprenable) → `data/snapshots/open_buildings_*` ; la demande est alors répartie selon le bâti |

## Paramètres et scénarios

`params/base.yaml` est la **seule** source de vérité. Un scénario (`params/scenarios/*.yaml`) ne contient que
ce qui change. Il peut hériter d'autres scénarios, par exemple `crise_jury` = panne + pluies + nouveau quartier.
Pour confirmer un paramètre avec la mairie, ajouter son chemin dans `meta.confirmes`.

## Arborescence

```
backend/app/   params · ingest (contrat, validation, Laabal) · geo · optim · sim · ai · synth
apps/          dashboard (mairie) · terrain (PWA, coéquipier)
params/        base.yaml, scénarios, SCHEMA.md
data/          snapshots (non versionnés) · synthetic · zone · open · prepare (scripts)
docs/          contrat PWA ↔ API, rapport
tests/         fixtures/pieges
deploy/        nginx + image web
```

## Licences

- Code : [MIT](LICENSE).
- Données OpenStreetMap : © contributeurs OpenStreetMap, ODbL.
- Google Open Buildings v3 : CC BY 4.0 ou ODbL 1.0, au choix (voir `data/snapshots/README.md`).
- Jeu ouvert complet (points, tournées, demande, zones, signalements) : `python -m app.export`, détail dans [docs/DONNEES_OUVERTES.md](docs/DONNEES_OUVERTES.md).
- Les exports de signalements vérifiés et synthétiques sont **séparés**.

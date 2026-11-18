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

## Démarrer en local (Windows)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m app.synth          # données synthétiques et pièges
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Dans un autre terminal :

```powershell
cd apps/dashboard
npm install
npm run dev                                # http://localhost:5173
```

Charger les données synthétiques : bouton **Importer un GeoJSON** du tableau de bord, puis
`data/synthetic/signalements_synthetiques.geojson`.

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
| `pip install -e ".[geo]"` puis `python ../data/prepare/fetch_osm.py` | Instantané OSM : routes, limites, lieux |
| `python ../data/prepare/fetch_open_buildings.py` | Bâtiments Open Buildings (URL à vérifier, voir le script) |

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
- Open Buildings : licence à vérifier et à reporter dans `data/snapshots/README.md`.
- Les exports de signalements vérifiés et synthétiques sont **séparés**.

# Intégration PWA terrain ↔ plateforme

La PWA terrain (`pwa/`, avec son backend : agents authentifiés, rapports idempotents, photos floutées) et la plateforme (`backend/` et `apps/dashboard/` : vérification Laabal, plan, simulation, IA) sont reliées par un **pont d'ingestion à double sens**. Le code de la PWA n'est pas modifié.

```
Téléphone ──► PWA (pwa/backend :8001, laabal.db) ──pont──► Plateforme (:8000) ──► Laabal, plan, simulation
   ▲                                              ◄──pont── statuts et décisions Laabal
   └──────── « Mes signalements » : à vérifier / confirmé / rejeté (GET /api/reports/status de la PWA)
```

## Ports en démo intégrée

| Service | Port | Commande |
|---|---|---|
| Plateforme (API) | 8000 | `cd backend; .venv\Scripts\python -m uvicorn app.main:app --port 8000` |
| Tableau de bord mairie | 5173 | `cd apps\dashboard; npm run dev` |
| Backend PWA | **8001** | `cd pwa\backend; $env:PORT=8001; .venv\Scripts\python run.py --seed` |
| PWA (préversion) | 4173 | `cd pwa\frontend; $env:API_PROXY_TARGET="http://127.0.0.1:8001"; pnpm build; pnpm preview` |

Le backend PWA et la plateforme utilisent tous les deux le port 8000 par défaut. **En démo intégrée, la PWA passe sur 8001** grâce à ses propres variables `PORT` et `API_PROXY_TARGET`, sans toucher à son code.

## Le pont

- **Synchronisation manuelle** : `POST /api/pont-pwa/synchroniser` (bilan : lus, transférés, photos, sans position, statuts renvoyés). État : `GET /api/pont-pwa/etat`.
- **Synchronisation automatique** : lancer la plateforme avec `$env:OUAGA_PONT_PWA_AUTO=10` pour un passage toutes les 10 s.
- **En ligne de commande** : `cd backend; .venv\Scripts\python -m app.ingest.pont_pwa --boucle 10`.
- **Base PWA** : `pwa/backend/data/laabal.db` et `pwa/backend/data/photos/` par défaut. Variables `OUAGA_PWA_DB` et `OUAGA_PWA_PHOTOS` pour en indiquer d'autres.
- **Démonstration de bout en bout**, avec les deux serveurs lancés : `cd backend; .venv\Scripts\python ..\data\prepare\demo_pont_pwa.py`. Elle enchaîne :
  1. connexion de `agent1` ;
  2. rapport GPS avec photo ;
  3. pont ;
  4. confirmation Laabal ;
  5. pont ;
  6. l'agent voit `confirme`.

### Aller : PWA → plateforme

Chaque rapport garde **le même UUID**. Il passe par le **même circuit** que tout signalement : contrôles, pièges, doublons, file Laabal. Un piège injecté par la PWA est donc traité comme les autres.

| PWA | Plateforme | Remarque |
|---|---|---|
| `category` : `depotoir_sauvage` / `bac_plein` / `caniveau_bouche` / `autre` | `type_depot` : `mixte` / `menager` / `autre` / `autre` | catégorie d'origine gardée en tête du commentaire `[PWA : …]` |
| `volumeEstimate` : `faible` / `moyen` / `important` | `volume` : `sac` / `brouette` / `charrette` | correspondance provisoire |
| position GPS (`accuracyM`) | `precision_m` réelle | |
| position manuelle | `precision_m = 100` | donc `GPS_IMPRECIS`, à vérifier |
| pas de position | non transmis (`sans_position`) | retenté à chaque passage |
| `deviceId` | `appareil` | **le nom et l'identifiant de l'agent ne sont jamais transmis** |
| photo `photos/{id}.jpg` | `PUT` photo de la plateforme | empreinte du fichier réellement transmis : la PWA réencode à la réception |

Si une photo est annoncée mais pas encore arrivée, le pont attend jusqu'à 30 min, puis transmet le signalement sans photo. Un signalement envoyé ne se modifie plus.

### Retour : plateforme → PWA

À chaque passage :
- le statut de la plateforme (`a_verifier`, `confirme`, `rejete`, `fusionne`) est réécrit dans `reports.status` de la PWA ;
- la dernière décision Laabal (équipe, décision, motif) est ajoutée **une seule fois** dans `report_decisions`.

Cette table était prévue côté PWA pour le circuit Laabal.

## Tests

[`backend/tests/test_pont_pwa.py`](../backend/tests/test_pont_pwa.py) construit une base PWA avec **le schéma lu dans `pwa/backend/app/db.py`**. Si l'équipe PWA change son schéma, le test casse au lieu de laisser le pont échouer en silence. Les tests couvrent :
- conversion, idempotence et photo transmise ;
- photo réencodée par la PWA ;
- position absente ou manuelle ;
- piège hors périmètre rejeté puis renvoyé à l'agent ;
- décision Laabal renvoyée sans doublon.

## À valider avec l'équipe

- Les correspondances catégorie → type et volume → pictogramme. On pourrait aussi aligner directement les deux vocabulaires.
- Les ports définitifs pour la démo.
- À terme, faut-il que la PWA appelle directement `/api/signalements` (contrat v1) au lieu de passer par le pont ?

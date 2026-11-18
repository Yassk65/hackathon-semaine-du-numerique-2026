# Laabal – Signaler (PWA terrain + backend)

Application de signalement des dépôts d'ordures pour le projet d'assainissement de Ouagadougou.
L'agent signale **hors ligne** (GPS + photo floutée sur le téléphone) ; la file part
automatiquement au retour du réseau, **sans doublon**.

```
pwa/
├── backend/    FastAPI + SQLite (WAL) : auth agents, réception idempotente rapports/photos, statuts
├── frontend/   PWA Vite + React + TypeScript : Dexie, MediaPipe, service worker Workbox
├── docs/       HYPOTHESES.md (choix et limites), SCENARIO.md (scénario d'acceptation)
├── demo.ps1    démo locale en une commande (Windows)
└── demo.sh     idem (Linux/macOS)
```

## Prérequis

- Python 3.12+ (testé en 3.14)
- Node.js 20+ (testé en 24) et **pnpm** (`corepack enable`). `npm` fonctionne aussi.
- Chrome (bureau ou Android) ; Chrome de bureau sert aussi au test e2e automatisé.

Aucun service distant au runtime : modèles MediaPipe (`frontend/public/models`), WASM
(copié depuis `node_modules` vers `frontend/public/wasm`) et polices (polices système) sont locaux.

## Démarrage rapide

```powershell
cd pwa
.\demo.ps1          # ou ./demo.sh
```

Ouvre <http://localhost:4173>, connectez-vous avec `agent1` / `laabal2026`.

## Backend

```powershell
cd pwa\backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py --seed        # une commande : .env, base, agents de démo, serveur :8000
```

Sous Linux/macOS : `.venv/bin/python` au lieu de `.venv\Scripts\python`.

`run.py` crée `backend/.env` (avec un `JWT_SECRET` aléatoire) s'il n'existe pas, initialise
`data/laabal.db` en mode WAL, puis lance uvicorn. `--reload` pour le développement.

### Variables d'environnement (`backend/.env`, modèle : `.env.example`)

| Variable | Défaut | Rôle |
|---|---|---|
| `JWT_SECRET` | *(généré)* | Secret HS256 des jetons d'accès, 32 caractères min. Jamais commité. |
| `DB_PATH` | `data/laabal.db` | Base SQLite |
| `PHOTOS_DIR` | `data/photos` | Photos reçues (`{id}.jpg`) |
| `ZONE_FILE` | `config/zone.json` | Zone de travail (rectangle ou polygone) pour le drapeau `hors_zone` |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:4173` | Origines autorisées (inutile via le proxy) |
| `ACCESS_TTL_S` / `REFRESH_TTL_S` | `900` / `2592000` | 15 min / 30 jours |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Écoute |

### Comptes agents (pas d'inscription libre)

```powershell
.venv\Scripts\python scripts\seed.py                       # agent1, agent2, superviseur / laabal2026
.venv\Scripts\python scripts\create_agent.py create --username awa --display-name "Awa Kaboré"
.venv\Scripts\python scripts\create_agent.py disable --username awa    # révoque aussi ses sessions
.venv\Scripts\python scripts\create_agent.py enable --username awa
.venv\Scripts\python scripts\create_agent.py password --username awa
.venv\Scripts\python scripts\create_agent.py list
```

Le mot de passe est demandé masqué (8 caractères minimum), stocké en Argon2id.

### API

| Méthode | Chemin | Rôle |
|---|---|---|
| `POST` | `/api/auth/login` | `{username, password, deviceId}` → jetons (débit limité par IP et identifiant) |
| `POST` | `/api/auth/refresh` | `{refreshToken, deviceId}` → rotation du refresh token |
| `POST` | `/api/reports` | Création idempotente (`Idempotency-Key: <id>`) : 201, puis 200 `duplicate: true` |
| `PUT` | `/api/reports/{id}/photo` | JPEG ≤ 3 Mo, `X-Photo-Sha256`, réencodé sans EXIF, idempotent |
| `GET` | `/api/reports/status?ids=a,b` | Statuts des rapports de l'agent authentifié |
| `GET` | `/api/health` | Santé |

Documentation interactive : <http://127.0.0.1:8000/docs>.

Vérifier ce que le serveur a stocké (agent, appareil, dates, position, photo sans EXIF) :

```powershell
.venv\Scripts\python scripts\inspect_report.py --last
exiftool data\photos\<id>.jpg        # si exiftool est installé : aucune balise EXIF/GPS
```

## Frontend

```powershell
cd pwa\frontend
pnpm install
pnpm demo      # build de production + preview http://localhost:4173 (service worker actif, hors ligne OK)
pnpm dev       # développement http://localhost:5173 (sans service worker : pas de hors ligne)
```

`/api` est relayé vers le backend par le proxy de Vite (dev et preview) : même origine, pas de CORS.
Variables facultatives : voir `frontend/.env.example` (`API_PROXY_TARGET`, `ALLOWED_HOSTS`,
`VITE_API_BASE`).

Les modèles sont déjà dans `public/models/`. Pour les retélécharger (une fois, à l'installation) :
`node scripts/fetch-models.mjs`. Fichiers précachés : `node scripts/list-precache.mjs` après un build.

## Tester sur un téléphone Android

Le GPS, la caméra et le service worker exigent un **contexte sécurisé** (HTTPS ou `localhost`).
Lancez d'abord la démo (`demo.ps1`, ou backend + `pnpm demo`), puis au choix :

1. **Câble USB (le plus simple, sans HTTPS)** : activez le débogage USB sur le téléphone, ouvrez
   `chrome://inspect/#devices` sur le PC → *Port forwarding* → `4173` → `localhost:4173`.
   Sur le téléphone, ouvrez `http://localhost:4173` dans Chrome (`localhost` est sécurisé).
   Équivalent en ligne de commande : `adb reverse tcp:4173 tcp:4173`.
2. **Cloudflare Tunnel** : `cloudflared tunnel --url http://localhost:4173` → ouvrez l'URL
   `https://….trycloudflare.com` affichée sur le téléphone.
3. **ngrok** : `ngrok http 4173` → URL `https://….ngrok-free.app`.

Ces hôtes sont déjà autorisés par Vite (`allowedHosts`). Le tunnel ne sert qu'au test ; l'app ne
dépend d'aucun service distant. Ensuite : Chrome ⋮ → *Installer l'application*, puis testez en
mode avion (voir `docs/SCENARIO.md`).

## Tests

```powershell
# Backend (57 tests) : auth, idempotence, 403/422, drapeaux, photo
cd pwa\backend ; .venv\Scripts\python -m pytest

# Frontend (43 tests, Vitest + fake-indexeddb) : saveReport atomique, synchro, verrouillage, GPS, zones
cd pwa\frontend ; pnpm test

# Scénario d'acceptation de bout en bout dans Chrome (backend + `pnpm demo` lancés)
cd pwa\frontend ; pnpm e2e          # 16 étapes (hors ligne, photo, rejeux, coupure réseau, Background Sync…)
pnpm e2e:update                     # mise à jour du service worker sans perte de données (~1 min 30)
```

Le scénario e2e utilise le Chrome installé (`E2E_CHROME=<chemin>` pour un autre Chromium,
`E2E_HEADED=1` pour voir le navigateur). Captures d'écran dans `frontend/e2e/out/`.

## Ce qui n'est pas fait

- Carte hors ligne MapLibre + PMTiles (phase optionnelle) et donc le pin de correction manuelle.
- Hors périmètre : tableau de bord, tournées, import/export, applications natives.

Détails, hypothèses et limites : [`docs/HYPOTHESES.md`](docs/HYPOTHESES.md).

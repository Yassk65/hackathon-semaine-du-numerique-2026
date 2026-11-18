# Contrat PWA terrain ↔ API — v1

> **But :** que la PWA terrain et le backend puissent avancer **en parallèle** sans se bloquer.
> Ce document est la référence commune. Si quelque chose n'y est pas, on décide à deux et on l'ajoute ici.
>
> | Côté | Qui | Fichiers |
> |---|---|---|
> | PWA terrain | coéquipier PWA | `apps/terrain/` |
> | API, ingestion, base | équipe backend | `backend/app/ingest/`, `backend/app/api/` |
>
> **Sources de vérité, à garder synchronisées :**
> - [`backend/app/ingest/schema.py`](../backend/app/ingest/schema.py) : les modèles Pydantic, qui valident réellement les données.
> - [`docs/contrat/*.schema.json`](contrat/) : les JSON Schema générés par `python -m app.ingest.export_schema`.
> - [`docs/contrat/contrat.ts`](contrat/contrat.ts) : les types TypeScript, **à copier tels quels** dans `apps/terrain/src/contrat.ts`.
> - [`docs/contrat/exemples/`](contrat/exemples/) : des requêtes et réponses d'exemple.

---

## 1. Règles non négociables (elles viennent du plan)

1. **Hors connexion d'abord.** La capture, l'enregistrement et la reprise après fermeture ne dépendent jamais du réseau.
2. **L'identifiant est fixe.** Chaque signalement reçoit un `id` UUID v4 **généré sur le téléphone à la création** (`crypto.randomUUID()`). Il ne change jamais. Un renvoi ne crée donc jamais de doublon.
3. **Un signalement envoyé ne se modifie plus.** Une fois `envoye`, il est verrouillé sur le téléphone. Pour corriger, on crée un nouveau signalement avec un nouvel `id`.
4. **La photo originale ne touche jamais le disque ni le réseau.** Seul le JPEG **flouté et réencodé** (donc sans EXIF) est écrit dans IndexedDB et envoyé. Pas de Cache API, pas de localStorage, pas de copie dans la galerie.
5. **Si la détection échoue, pas de photo.** On garde le signalement sans photo (`photo` absent). On n'envoie jamais une photo non floutée.
6. **La photo est facultative.** Un signalement sans photo est valide.
7. **Le serveur décide du statut.** La PWA affiche `statut_serveur` et ses motifs, mais ne valide jamais rien elle-même. Seule la brigade Laabal confirme un signalement.

---

## 2. Environnement de développement

| Service | URL de dev | Notes |
|---|---|---|
| API | `http://localhost:8000` | Documentation interactive sur **`/docs`** (Swagger) : on peut y tester chaque endpoint à la main |
| Tableau de bord | `http://localhost:5173` | |
| PWA terrain | `https://localhost:5174` | port **5174** |

- **Proxy obligatoire.** La PWA appelle toujours des chemins relatifs `/api/...`. En dev, le Vite de la PWA redirige `/api` vers `http://localhost:8000` (`server.proxy`). On a ainsi une seule origine : pas de souci CORS ni de contenu mixte.
- **HTTPS sur téléphone.** Le service worker, la géolocalisation et la caméra exigent HTTPS, sauf sur `localhost`. Pour tester sur un vrai téléphone branché sur le même Wi-Fi : `@vitejs/plugin-basic-ssl` + `vite --host`, puis ouvrir `https://<IP-du-PC>:5174` et accepter le certificat.
- **Démarrer l'API :**
  ```
  cd backend
  .venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
  ```
- **En production (Docker / nginx) :** la PWA est servie sous `/terrain/` (Vite `base: "/terrain/"`), l'API sous `/api/`, sur la même origine.

---

## 3. Format d'un signalement (GeoJSON)

Un signalement est une **Feature GeoJSON de type Point**. Le même format sert à la PWA, aux imports GeoJSON et aux exports de données ouvertes.

```json
{
  "type": "Feature",
  "geometry": { "type": "Point", "coordinates": [-1.5197, 12.3714] },
  "properties": {
    "schema_version": 1,
    "id": "3f1c2a9e-8b7d-4e21-9c55-1a2b3c4d5e6f",
    "cree_le": "2026-11-18T09:30:00Z",
    "appareil": "a7d2e0c4-1f3b-4c8a-b9e6-0d1c2b3a4f5e",
    "equipe": "Equipe 3",
    "type_depot": "menager",
    "volume": "brouette",
    "precision_m": 8.5,
    "commentaire": "Au bord du caniveau, derrière le marché",
    "origine": "terrain",
    "photo": {
      "sha256": "9b74…4a5b",
      "largeur": 1600, "hauteur": 1200, "octets": 412345,
      "floutage": { "detection_ok": true, "visages": 2, "plaques": 1, "zones_manuelles": 0 }
    }
  }
}
```

| Champ | Type | Obligatoire | Règle |
|---|---|---|---|
| `geometry.coordinates` | `[lon, lat]` | oui | **Ordre GeoJSON : longitude d'abord.** Ouaga ≈ `[-1.52, 12.37]`. |
| `schema_version` | `1` | oui | Toujours `1` pour l'instant. Une autre valeur est rejetée (`VERSION_SCHEMA`). |
| `id` | UUID v4 | oui | Généré à la création, ne change jamais. |
| `cree_le` | ISO 8601 **avec fuseau** | oui | `new Date().toISOString()`. Sans fuseau, c'est un rejet 422. |
| `appareil` | UUID v4 | oui | Tiré au 1er lancement, stocké dans `config`. Anonyme : aucun numéro ni nom. |
| `equipe` | texte ≤ 60 | non | Choisi une fois dans les réglages de la PWA. |
| `type_depot` | enum | oui | `menager` · `plastiques` · `gravats` · `vegetaux` · `mixte` · `autre` |
| `volume` | enum | oui | `sac` · `brouette` · `charrette` · `camion` (pictogrammes). Les m³ correspondants sont dans `/api/terrain/config`. |
| `precision_m` | nombre > 0 | oui | `coords.accuracy` du navigateur. |
| `commentaire` | texte ≤ 500 | non | |
| `origine` | enum | non | `terrain` par défaut. La PWA envoie toujours `terrain`. |
| `photo` | objet | non | Présent **seulement** si un JPEG flouté sera envoyé. |
| `photo.sha256` | hex 64 minuscule | oui si `photo` | SHA-256 **des octets exacts** envoyés au `PUT` (`crypto.subtle.digest`). |
| `photo.largeur` / `hauteur` | entier | oui si `photo` | En pixels, ≤ 4096. |
| `photo.octets` | entier | oui si `photo` | ≤ `photo_octets_max` (3 Mo). |
| `photo.floutage` | objet | oui si `photo` | Compte rendu du floutage (preuve affichée au jury). |

**Champs inconnus = rejet 422.** Le schéma est strict (`extra="forbid"`) : on n'ajoute pas de champ sans mettre à jour le contrat.

---

## 4. Endpoints

### 4.1 `GET /api/sante`
`200 {"ok": true, "version": "0.1.0"}`. Sert à tester la connectivité. Pour savoir si on est en ligne, ne pas se fier à `navigator.onLine` seul.

### 4.2 `GET /api/terrain/config`
À mettre en cache au démarrage (table `config`, clé `config_terrain`). Elle sert hors ligne.
```json
{
  "schema_version": 1,
  "version_parametres": 1,
  "bbox": [-1.64, 12.25, -1.40, 12.48],
  "types_autorises": ["menager", "plastiques", "gravats", "vegetaux", "mixte", "autre"],
  "volumes": { "sac": 0.05, "brouette": 0.3, "charrette": 1.0, "camion": 6.0 },
  "precision_gps_max_m": 50,
  "photo_octets_max": 3000000,
  "photo_cote_max_px": 1600
}
```
La PWA peut prévenir l'utilisateur, sans le bloquer, s'il est hors de la `bbox` ou si `precision_m` dépasse `precision_gps_max_m`. Le serveur re-contrôle de toute façon.

### 4.3 `POST /api/signalements` — envoyer un signalement
Corps : une Feature (`Content-Type: application/json`).

| HTTP | Quand | Corps | Ce que fait la PWA |
|---|---|---|---|
| **201** | Nouveau signalement enregistré | `ReponseSignalement` | `etat_local = envoye`, enregistre `statut_serveur` et `motifs`. Si `photo_attendue`, envoie la photo. |
| **200** | Même `id`, **même contenu**, déjà reçu (renvoi après coupure) | `ReponseSignalement` avec `deja_recu: true` | Pareil que 201. **Ce n'est pas une erreur.** |
| **409** | Même `id`, **contenu différent** | `ReponseErreur` code `CONFLIT_ID` | `a_corriger`. Ne devrait jamais arriver si la règle 3 est respectée. |
| **422** | Mal formé : champ manquant ou invalide, version, géométrie | `ReponseErreur` avec la liste `erreurs` | `a_corriger`, **pas de nouvel essai automatique**. Afficher le message. |
| 5xx / réseau / 429 | Panne | — | `erreur`, nouvel essai automatique (voir §6). |

`ReponseSignalement` :
```json
{ "id": "3f1c…", "statut": "a_verifier", "recu_le": "2026-11-18T09:31:02Z",
  "motifs": [{ "code": "GPS_IMPRECIS", "message": "Précision GPS 120 m > 50 m" }],
  "photo_attendue": true, "deja_recu": false }
```
⚠️ **Un rejet métier renvoie quand même 201** (par exemple hors périmètre, date future ou trop ancienne). Le signalement est enregistré pour la traçabilité, avec `statut: "rejete"` et ses motifs. La PWA passe en `envoye` et affiche « Rejeté : <motif> ».

### 4.4 `PUT /api/signalements/{id}/photo` — envoyer la photo floutée
Corps : **octets bruts du JPEG** (`Content-Type: image/jpeg`), pas de multipart. On l'envoie **après** le 201 ou 200 du signalement.

| HTTP | Quand | Ce que fait la PWA |
|---|---|---|
| **204** | Photo reçue, ou déjà reçue avec le même SHA-256 (idempotent) | `photo_etat = envoyee`. **On peut alors supprimer le blob local.** |
| 404 | Signalement inconnu | Renvoyer d'abord le signalement. |
| 409 | SHA-256 différent de `photo.sha256` déclaré, ou aucune photo déclarée dans le signalement | `photo_etat = erreur` (bug de calcul de l'empreinte). |
| 422 | Le JPEG contient un bloc **EXIF** : le serveur refuse, par sécurité | `photo_etat = erreur`. Bug : l'image n'a pas été réencodée par le canvas. |
| 413 | Plus de 3 Mo | `photo_etat = erreur` (recompresser). |
| 415 | Pas un JPEG | `photo_etat = erreur`. |
| 5xx / réseau | Panne | Nouvel essai automatique. |

### 4.5 `POST /api/signalements/lot` — envoi groupé (facultatif, utile après une longue période hors ligne)
Corps : `{"type": "FeatureCollection", "features": [...]}`, 500 au maximum. Réponse **200** avec un résultat **par élément**. Un élément invalide n'invalide pas le lot.
```json
{ "resultats": [
  { "index": 0, "id": "3f1c…", "http": 201, "resultat": { "...ReponseSignalement" } },
  { "index": 1, "id": null,    "http": 422, "resultat": { "code": "CHAMP_INVALIDE", "message": "…", "erreurs": [] } }
]}
```
Les photos restent envoyées une par une avec `PUT`. **C'est le même circuit que l'import GeoJSON du tableau de bord.**

### 4.6 `GET /api/signalements/{id}` et `GET /api/signalements?appareil=<uuid>`
Renvoient le statut à jour (un `ReponseSignalement`, ou une liste), pour rafraîchir l'écran « Mes signalements » quand Laabal a confirmé ou rejeté. 404 si l'`id` est inconnu.

---

## 5. Motifs (codes stables, messages à traduire dans l'interface)

| Code | Effet | Message suggéré dans la PWA |
|---|---|---|
| `CHAMP_INVALIDE` | 422, rien n'est enregistré | « Formulaire incomplet ou invalide » |
| `GEOMETRIE_INVALIDE` | 422 | « Position invalide » |
| `VERSION_SCHEMA` | 422 | « Mettez l'application à jour » |
| `CONFLIT_ID` | 409 | « Conflit : recréez le signalement » |
| `HORS_PERIMETRE` | 201, `rejete` | « Hors de la commune » |
| `DATE_FUTURE` | 201, `rejete` | « Date du téléphone incorrecte » |
| `TROP_ANCIEN` | 201, `rejete` | « Signalement trop ancien » |
| `TYPE_NON_AUTORISE` | 201, `rejete` | « Type de dépôt non accepté » |
| `GPS_IMPRECIS` | 201, `a_verifier` | « Position imprécise, à vérifier » |
| `DOUBLON_PROBABLE` | 201, `a_verifier` | « Déjà signalé à proximité ? » |
| `VITESSE_IMPOSSIBLE` | 201, `a_verifier` | « À vérifier » |
| `INONDATION_APPAREIL` | 201, `a_verifier` | « À vérifier » |
| `PHOTO_REPETEE` | 201, `a_verifier` | « Photo déjà utilisée » |

Pour les motifs anti-triche (`VITESSE_IMPOSSIBLE`, `INONDATION_APPAREIL`), la PWA affiche un message neutre, pour ne pas expliquer comment contourner les contrôles.

---

## 6. Synchronisation

```mermaid
sequenceDiagram
    participant U as Utilisateur
    participant P as PWA (IndexedDB)
    participant A as API
    U->>P: Capture (GPS + formulaire + photo floutée)
    P->>P: id = randomUUID(), etat_local = en_attente
    Note over P: fonctionne en mode avion
    P-->>A: POST /api/signalements (quand le réseau revient)
    A-->>P: 201 (ou 200 deja_recu)
    P->>P: etat_local = envoye
    P-->>A: PUT /api/signalements/{id}/photo (si photo_attendue)
    A-->>P: 204
    P->>P: photo_etat = envoyee, supprime le blob
```

- **Déclencheurs :** ouverture de l'app, événement `online`, Background Sync (tag `sync-signalements`, Chromium seulement), et un minuteur toutes les 30 s tant que l'app est ouverte et qu'il reste des envois en attente.
- **Ordre :** par `cree_le` croissant, **un envoi à la fois** (réseau faible).
- **Nouveaux essais :** seulement pour `erreur`. Délais d'attente successifs : 5 s, 15 s, 1 min, 5 min, puis 15 min au maximum (champ `prochain_essai`). Pas de nouvel essai pour `a_corriger`.
- **Verrou :** une seule synchronisation à la fois (onglet et service worker), avec `navigator.locks.request("sync")`.
- **Délai d'attente :** 15 s par requête (`AbortController`).

---

## 7. Stockage local (Dexie / IndexedDB)

```ts
import Dexie, { type Table } from "dexie";
import type { SignalementLocal, PhotoLocale, ConfigLocale } from "./contrat";

export class TerrainDB extends Dexie {
  signalements!: Table<SignalementLocal, string>;
  photos!: Table<PhotoLocale, string>;
  config!: Table<ConfigLocale, string>;
  constructor() {
    super("ouaga-terrain");
    this.version(1).stores({
      signalements: "id, etat_local, prochain_essai, maj_le",
      photos: "id",
      config: "cle",
    });
  }
}
```
- Les types complets sont dans `contrat.ts` (`SignalementLocal`, `PhotoLocale`, `ConfigLocale`).
- On crée le signalement et sa photo dans **une seule transaction**. Pas de signalement à moitié écrit.
- Appeler `navigator.storage.persist()` au 1er lancement, pour que le navigateur ne vide pas la file.
- Pour changer le schéma local : `this.version(2)...` avec une fonction `upgrade`. Ne jamais modifier la version 1.

---

## 8. Photo et vie privée : chaîne de traitement exigée

1. **Capture :** de préférence `getUserMedia`, une image du flux dessinée dans un canvas. Ainsi aucune copie ne part dans la galerie. Si ce n'est pas possible, `<input type="file" accept="image/*" capture="environment">`. Dans ce second cas, le `File` reste **en mémoire uniquement** et n'est jamais écrit.
2. **Orientation :** `createImageBitmap(file, { imageOrientation: "from-image" })` applique l'orientation EXIF avant qu'on la perde.
3. **Redimensionnement :** côté long ≤ `photo_cote_max_px` (1600).
4. **Détection :** visages avec MediaPipe Face Detector, plaques avec le modèle ONNX via onnxruntime-web. Tout tourne **dans le navigateur**, avec des modèles **préchargés par le service worker** pour fonctionner hors ligne.
5. **Masquage :** chaque zone détectée est **agrandie de 20 %**, puis **pixelisée fortement, ou remplie d'une couleur unie**. Un simple flou gaussien léger peut être en partie inversé : à éviter.
6. **Aperçu et outil manuel :** l'utilisateur voit le résultat, peut ajouter des rectangles de masquage au doigt (ils comptent dans `zones_manuelles`), puis valide.
7. **Réencodage :** `canvas.toBlob(cb, "image/jpeg", 0.8)`. Le nouveau fichier ne contient **aucune métadonnée EXIF**.
8. **Empreinte :** `sha256` calculé sur **ce blob exact**.
9. **Nettoyage :** `bitmap.close()`, on libère le `File` d'origine et on révoque les URL `blob:` temporaires.
10. **Échec à n'importe quelle étape** (modèle absent ou exception) : `photo` absent, et on enregistre quand même le signalement. Le message affiché : « Photo non jointe (masquage impossible) ».

**Licences des modèles :**
- Le détecteur de visage MediaPipe est sous Apache 2.0, ce qui convient.
- Pour les plaques, **éviter les poids Ultralytics YOLO** : ils sont sous **AGPL-3.0**, incompatible avec notre licence MIT.
- Il faut choisir un modèle sous licence permissive et noter sa source et sa licence dans `apps/terrain/public/models/README.md`.

---

## 9. Schéma de la base serveur (SQLite, pour information)

La PWA n'y touche pas directement. C'est l'équivalent serveur de ce qu'elle envoie.

```sql
CREATE TABLE signalements (
  id            TEXT PRIMARY KEY,            -- UUID du téléphone (idempotence)
  empreinte     TEXT NOT NULL,               -- sha256 du JSON canonique → détection 409
  feature_json  TEXT NOT NULL,               -- Feature reçue telle quelle
  lon REAL NOT NULL, lat REAL NOT NULL,
  cree_le       TEXT NOT NULL,               -- horloge du téléphone (UTC)
  recu_le       TEXT NOT NULL,               -- horloge du serveur (UTC)
  appareil      TEXT NOT NULL,
  equipe        TEXT,
  type_depot    TEXT NOT NULL,
  volume        TEXT NOT NULL,
  volume_m3     REAL NOT NULL,               -- d'après signalements.volume_m3 au moment de la réception
  precision_m   REAL NOT NULL,
  origine       TEXT NOT NULL CHECK (origine IN ('synthetique','estimee','terrain')),
  canal         TEXT NOT NULL CHECK (canal IN ('pwa','lot','import_geojson')),
  statut        TEXT NOT NULL CHECK (statut IN ('recu','a_verifier','confirme','fusionne','rejete')),
  motifs_json   TEXT NOT NULL DEFAULT '[]',
  score_priorite REAL,                       -- trie la file Laabal, ne valide JAMAIS
  fusionne_dans TEXT REFERENCES signalements(id),
  photo_sha256  TEXT,                        -- déclaré
  photo_recue   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_sig_appareil ON signalements(appareil, cree_le);
CREATE INDEX ix_sig_statut   ON signalements(statut);

CREATE TABLE photos (
  signalement_id TEXT PRIMARY KEY REFERENCES signalements(id),
  sha256  TEXT NOT NULL,
  octets  INTEGER NOT NULL,
  chemin  TEXT NOT NULL,                     -- fichier sur disque (JPEG déjà flouté)
  recu_le TEXT NOT NULL
);

CREATE TABLE decisions (                     -- journal Laabal : on ajoute, on n'efface jamais
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  signalement_id TEXT NOT NULL REFERENCES signalements(id),
  decision  TEXT NOT NULL CHECK (decision IN ('confirmer','fusionner','rejeter','remettre_a_verifier')),
  motif     TEXT NOT NULL,
  cible_id  TEXT REFERENCES signalements(id), -- pour une fusion
  equipe    TEXT NOT NULL,
  decide_le TEXT NOT NULL
);

CREATE TABLE rejets_techniques (             -- journal des 422 (PWA et imports), sans photo
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recu_le TEXT NOT NULL,
  canal   TEXT NOT NULL,
  source  TEXT,                              -- nom du fichier importé ou appareil
  index_element INTEGER,
  code    TEXT NOT NULL,
  message TEXT NOT NULL,
  extrait TEXT                               -- JSON tronqué à 2 ko
);
```

---

## 10. Tests d'acceptation (à faire ensemble avant la démo)

- [ ] **Mode avion :** créer 3 signalements (dont 1 sans photo), fermer l'app, la rouvrir. Les 3 sont là, `en_attente`.
- [ ] **Retour du réseau :** synchronisation automatique, les 3 passent en `envoye`, et les photos sont reçues (204).
- [ ] **Renvoi :** forcer un deuxième envoi du même signalement. On reçoit `200 deja_recu: true` et **aucun doublon** côté serveur.
- [ ] **Coupure au milieu de l'envoi** (couper le Wi-Fi pendant le POST). Au retour du réseau, ni perte ni doublon.
- [ ] **Confidentialité :**
  - DevTools > Application > IndexedDB : seuls des JPEG floutés.
  - DevTools > Network : seuls des JPEG floutés, sans EXIF (vérifié avec `exiftool` sur une photo récupérée).
  - Aucune image dans Cache Storage.
- [ ] **Échec de détection** (modèle supprimé) : le signalement est enregistré **sans** photo.
- [ ] **Hors périmètre** (position simulée dans DevTools > Sensors, à Bobo-Dioulasso) : 201, `rejete`, motif affiché.
- [ ] **Champ invalide** (volume modifié à la main dans IndexedDB) : `a_corriger`, et la synchronisation ne boucle pas.
- [ ] **Installation :** la PWA s'installe depuis Chrome Android et s'ouvre hors ligne avec le fond de carte.

---

## 11. Faire évoluer le contrat

- **Ajout facultatif** (nouveau champ optionnel) : on se met d'accord, puis on met à jour dans le **même commit** `schema.py`, `contrat.ts`, ce document et les JSON Schema. `schema_version` ne change pas.
- **Changement cassant** (renommer, rendre obligatoire, changer un type) : `schema_version: 2`, et le serveur accepte les versions 1 et 2 pendant la transition.
- **Pas de champ « temporaire » non documenté.** Le serveur le rejettera de toute façon (422).

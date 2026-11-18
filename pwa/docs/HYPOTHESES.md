# Hypothèses et limites connues

Choix faits sans validation préalable (règle : l'option la plus simple, notée ici).

## Environnement et outillage

- Les dossiers `pwa/backend` et `pwa/frontend` étaient vides : tout le code est neuf.
- `npm` est cassé sur le poste de développement (module interne `debug` manquant) : le frontend
  utilise **pnpm** (`pnpm-lock.yaml`, `pnpm-workspace.yaml` qui autorise le script d'installation
  d'esbuild, exigé par pnpm ≥ 11). `npm install` fonctionne aussi sur un poste sain.
- Versions figées sur des branches stables éprouvées plutôt que les toutes dernières majeures :
  Vite 7, Vitest 3, TypeScript 5.9, vite-plugin-pwa 1.3, `@mediapipe/tasks-vision` 0.10.35.
- Backend en `sqlite3` standard (pas de SQLAlchemy) : aucun existant à respecter, moins de code.
- Python 3.14 ; dépendances figées dans `backend/requirements.txt`.

## Données et horodatage

- Tous les horodatages (client et serveur) sont des entiers en **millisecondes epoch UTC**.
- Les modèles MediaPipe (`public/models/*.tflite`, 4,8 Mo) sont commités. Le WASM (11 Mo) est
  recopié depuis `node_modules` par `scripts/copy-wasm.mjs` avant `dev`/`build` (non commité).
- Seule la variante **SIMD** du WASM MediaPipe est servie/précachée (Chrome Android ≥ 91 la gère) ;
  cela divise par deux le volume précaché. Un navigateur sans SIMD n'aura que le masque manuel.
- Aucune police web : la pile de polices système suffit (rien à précacher, rien de distant).

## Réception des rapports (`POST /api/reports`)

- Première réception : **201**. Rejeu du même `id` par le même agent : **200** avec le résultat
  stocké et `"duplicate": true` (le client accepte aussi 409). Le contenu du rejeu est ignoré :
  la première version reçue fait foi.
- `Idempotency-Key` est facultatif ; s'il est présent et différent de l'`id` du corps : 422.
- `agentId` du corps : facultatif, ignoré s'il correspond au jeton, **403** sinon. `agent_id` et
  `device_id` stockés viennent toujours du jeton. Un `deviceId` de corps différent de celui du jeton
  ne bloque pas : drapeau `appareil_different`.
- Plausibilité des dates client : refus (422) avant le 01/01/2024 ou plus de 24 h dans le futur.
  Drapeau `horloge_decalee` au-delà de 5 min d'avance. Un téléphone à la date très fausse verra
  ses rapports passer en « à corriger » (motif affiché).
- Cohérence de position : `none` ⇒ pas de coordonnées et `a_corriger` ; `gps` ⇒ précision et
  horodatage obligatoires ; `manual` ⇒ coordonnées obligatoires.
- Drapeaux (jamais bloquants) : `position_absente`, `hors_zone` (zone `config/zone.json`, rectangle
  approximatif de l'agglomération, ou polygone), `precision_faible` (> 50 m), `doublon_probable`
  (même catégorie, ≤ 30 m, |Δ createdAt| ≤ 24 h, tous agents confondus), `horloge_decalee`,
  `appareil_different`. Le statut reste `recu` : le tri revient au circuit Laabal.
- Table `devices` : clé primaire composite `(id, agent_id)` car un téléphone peut être partagé.
- Zone en JSON (pas YAML) pour éviter une dépendance.

## Authentification

- Login : 401 `identifiants_invalides` (identifiant inconnu ou mot de passe faux, temps de réponse
  égalisé par un hash factice) ; 403 `agent_desactive` seulement si le mot de passe est correct.
- Limitation de débit **en mémoire** (un seul processus uvicorn) : 30 tentatives / 5 min par IP,
  10 échecs / 15 min par identifiant → 429 + `Retry-After`. Derrière le proxy Vite, l'IP vient de
  `X-Forwarded-For` (uvicorn ne fait confiance qu'à 127.0.0.1).
- Refresh token opaque (256 bits), stocké haché (SHA-256), rotation à chaque usage. Rejeu d'un jeton
  déjà tourné **dans les 2 minutes** : nouvelle rotation (réponse perdue sur réseau instable). Au-delà :
  vol présumé, tous les jetons de l'agent sur cet appareil sont révoqués.
- Chaque requête authentifiée relit `agents.active` : un agent désactivé est refusé immédiatement
  (401 `agent_desactive`), même avec un jeton d'accès encore valide. La désactivation révoque aussi
  ses refresh tokens.
- Déverrouillage hors ligne : PBKDF2-SHA256 calibré pour ~650 ms (min 100 000, max 5 000 000
  itérations). Le verrouillage est un **verrou d'interface** : les jetons restent en clair dans
  IndexedDB pour que la synchro tourne même app verrouillée. Un attaquant ayant accès aux fichiers du
  navigateur peut les lire ; c'est la limite d'une PWA sans stockage matériel sécurisé.
- Horloge : verrouillage et délai de 14 jours reposent sur l'horloge de l'appareil, qu'un utilisateur
  peut reculer. Accepté pour le terrain.
- 5 échecs : 30 s, puis 60, 120, 240, 480 s ; au 10e échec, reconnexion en ligne obligatoire.
- `lastOnlineCheckAt` est mis à jour par le login, chaque refresh réussi et toute réponse authentifiée
  2xx ; au déverrouillage, l'app fait un refresh si la dernière vérification date de plus d'1 h.
- Verrouillage automatique : 5 min sans interaction, y compris app en arrière-plan. Le verrou est un
  calque opaque (`inert` sur l'app) : un signalement en cours de saisie n'est pas perdu.
- Changement d'agent : les jetons de l'agent précédent sont conservés (`session` clé
  `agent:<id>`) pour envoyer ses rapports en attente ; son vérificateur de mot de passe est retiré.
  Si ses jetons sont refusés, ses rapports restent en attente jusqu'à sa reconnexion.
- Pas de bouton « Se déconnecter » (non demandé) : « Changer d'agent » sur l'écran verrouillé.
- Seed de démonstration : `agent1`, `agent2`, `superviseur`, mot de passe `laabal2026`.

## GPS

- `watchPosition` démarre à l'ouverture de l'écran « Nouveau signalement » (juste après le clic sur
  « Signaler ») ; la permission est demandée à ce moment. Enregistrer avant la fin fige la meilleure
  position obtenue.
- Erreurs `POSITION_UNAVAILABLE` / `TIMEOUT` : la recherche continue jusqu'à 30 s ; seul un refus
  (`PERMISSION_DENIED`) l'arrête aussitôt. Bouton « Relancer » pour une nouvelle recherche.
- Case « Position fausse : à corriger plus tard » ⇒ `positionStatus = a_corriger` (coordonnées GPS
  conservées). Le pin manuel (`positionSource = manual`) n'existe qu'avec la carte hors ligne.

## Synchronisation

- Verrou : Web Locks API (`navigator.locks`, partagé entre onglets et service worker), repli en
  mémoire. Une synchro demandée pendant qu'une autre tourne est fusionnée (nouveau passage à la fin).
  En plus, chaque rapport est « réservé » (`pending|error → syncing`) dans une transaction Dexie.
- 408 et 429 sont traités comme des erreurs temporaires (backoff), pas comme « à corriger ».
  Les autres 4xx (sauf 401/409) ⇒ `to_fix` avec le message serveur, sans nouvel essai automatique.
- Backoff : 5 s, 10 s, 20 s… plafond 15 min. Un minuteur relance la synchro à l'échéance, plus un
  filet de sécurité toutes les 60 s quand l'app est visible et en ligne.
- Erreur réseau : le rapport en cours passe en `error` et la boucle s'arrête ; les suivants restent
  `pending` sans compter d'échec.
- Jeton refusé (refresh 401, agent désactivé) : le rapport revient en `pending` sans compter d'échec,
  avec le motif « reconnexion requise ». Il repart à la reconnexion de son agent.
- Photo : 404 sur le PUT ⇒ le rapport est marqué non envoyé et sera reposté (serveur réinitialisé).
  Après succès complet, la ligne `photos` (blob) est supprimée ; le rapport garde `photoSha256`.
- « Envoyer maintenant » ignore les délais d'attente des rapports en `error`. « Réessayer » (détail)
  rend un rapport en `error` éligible tout de suite. Rien n'est proposé pour `to_fix` : le motif est
  affiché, la correction passe par le superviseur.
- Statut Laabal : rafraîchi à l'ouverture, après une synchro qui a envoyé quelque chose et au plus
  toutes les 5 min, pour les rapports synchronisés des 30 derniers jours.
- La synchro tourne aussi quand l'app est verrouillée (les jetons sont accessibles).
- Les rapports synchronisés restent dans IndexedDB (sans photo) : pas de purge automatique.

## Photo et floutage

- Détection : une passe sur l'image entière réduite à 640 px, plus des passes sur tuiles qui se
  chevauchent (3×3 pour les visages, 2×2 pour personnes et véhicules) afin de ne pas rater les petits
  sujets lointains ; doublons fusionnés. Coût : environ 15 inférences, de l'ordre d'1 à 2 s sur un
  téléphone milieu de gamme (à mesurer sur l'appareil cible).
- Modèles : BlazeFace *short range* (pas de modèle « longue portée » officiel dans MediaPipe Tasks)
  et EfficientDet-Lite0 int8 (COCO). Les visages lointains sont couverts par la boîte « personne ».
  Seuil 0,3 ; marges : +30 % visages, +10 % personnes, +6 % véhicules. Délégué **CPU** (le GPU
  échoue sur certains téléphones).
- Masquage : visages et zones manuelles en **rectangle opaque** ; personnes et véhicules en
  **pixellisation forte** (au plus ~6 blocs sur le petit côté). Véhicules : toute la boîte (plaques
  comprises), pas de détecteur de plaques.
- L'image de travail non floutée (≤ 1280 px) reste **en mémoire uniquement pendant l'édition**
  (nécessaire pour pouvoir retirer une zone) ; elle est effacée (`canvas.width = 0`) à la validation,
  à l'abandon ou en quittant l'écran. Le `File` d'origine n'est pas conservé (`input.value = ""`),
  le bitmap décodé est fermé aussitôt. Après validation, l'aperçu affiché est la version floutée ;
  modifier les zones impose de reprendre la photo.
- Les zones détectées touchées sont désactivées (contour gris pointillé) plutôt que supprimées, pour
  pouvoir les réactiver. Une zone manuelle touchée est supprimée.
- Échec du chargement des modèles ou de la détection : `autoFailed = true`, `detector = "none"`,
  avertissement et masque manuel seul. Échec du décodage : enregistrement sans photo possible.
- Côté serveur, la photo est réencodée (Pillow, qualité 85) : le fichier stocké diffère donc du
  fichier reçu. `photo_sha256` conserve l'empreinte **reçue** (celle du client), qui sert à
  l'idempotence. Photo d'un rapport inconnu : 404 ; empreinte différente de celle annoncée : 409 ;
  Content-Type ou signature non JPEG : 415 ; SHA-256 faux ou image illisible : 422 ; > 3 Mo : 413.
- Image de test e2e : composition d'une photo de rue de Ouagadougou (domaine public) et d'un portrait
  de test MediaPipe, avec EXIF factice (voir `frontend/e2e/fixtures/README.md`).

## PWA et hors ligne

- Stratégie `injectManifest` (service worker TypeScript `src/sw.ts`) : précache de l'app shell, des
  icônes, du manifeste, des 2 modèles et du WASM SIMD (~16 Mo au total, téléchargés à la 1re visite).
  `clientsClaim()` : l'app fonctionne hors ligne dès la première visite, sans rechargement.
- Mise à jour : mode `prompt`. Une bannière « Nouvelle version disponible » attend l'accord de
  l'agent (on n'interrompt pas une saisie). La base IndexedDB n'est jamais touchée par le service
  worker ; les évolutions de schéma passent par `db.version(n)` de Dexie.
- Background Sync : le service worker embarque le même moteur de synchro (même verrou Web Locks).
  Sur l'événement `sync`, il envoie la file même app fermée. Simple bonus : sans support, les autres
  déclencheurs suffisent. iOS/Firefox ne le gèrent pas.
- **Carte hors ligne (MapLibre + PMTiles) non réalisée** (phase optionnelle). Conséquences : pas de
  pin manuel (`positionSource = "manual"` jamais produit) ; une position douteuse se signale par la
  case « à corriger ». Piste : extraire la zone avec `pmtiles extract` depuis un build Protomaps,
  servir le fichier dans `public/`, le précacher, et ajouter un composant de carte facultatif.
- Pas de bouton « installer » : Chrome Android propose l'installation (menu ⋮ → « Installer
  l'application ») grâce au manifeste complet.

## Livrables

- `README.md` placé dans `pwa/` (racine de ce projet) : la racine du dépôt contient aussi le projet
  `cartographie/` d'une autre équipe.
- Le test e2e (`frontend/e2e/scenario.mjs`) utilise `playwright-core` avec le Chrome installé, sans
  télécharger de navigateur. Il simule le GPS (12,3714 ; -1,5197 ; ±8 m) et le mode avion de Chrome.
  Il ne remplace pas un essai sur un vrai téléphone (capteur GPS, appareil photo, performance).
- `exiftool` n'était pas installé sur le poste : l'absence d'EXIF est vérifiée avec Pillow et par
  lecture des segments JPEG (`scripts/inspect_report.py`) ; la commande exiftool est donnée dans le
  README pour le contrôle manuel.

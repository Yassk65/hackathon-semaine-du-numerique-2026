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

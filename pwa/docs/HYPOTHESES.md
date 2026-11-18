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

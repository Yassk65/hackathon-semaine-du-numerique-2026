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

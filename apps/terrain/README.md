# PWA terrain — point de départ

Le dossier est réservé au coéquipier PWA. **Lire d'abord [`docs/CONTRAT_PWA_API.md`](../../docs/CONTRAT_PWA_API.md).**

## Démarrage conseillé

```powershell
cd apps
npm create vite@latest terrain -- --template react-ts
cd terrain
npm install
npm install dexie workbox-window
npm install -D vite-plugin-pwa @vitejs/plugin-basic-ssl
```

`vite.config.ts` attendu (points imposés par le contrat) :

```ts
import react from '@vitejs/plugin-react'
import basicSsl from '@vitejs/plugin-basic-ssl'
import { VitePWA } from 'vite-plugin-pwa'
import { defineConfig } from 'vite'

export default defineConfig({
  base: '/terrain/',                       // servi sous /terrain/ en production (nginx)
  plugins: [react(), basicSsl(), VitePWA({ registerType: 'autoUpdate' /* + manifest, précache des modèles */ })],
  server: {
    port: 5174, strictPort: true, host: true, // host: true → accessible depuis le téléphone (même Wi-Fi)
    proxy: { '/api': 'http://localhost:8000' }, // toujours appeler /api/... en relatif
  },
})
```

- Copier [`docs/contrat/contrat.ts`](../../docs/contrat/contrat.ts) dans `src/contrat.ts` (sans le modifier).
- Exemples de requêtes et réponses : [`docs/contrat/exemples/`](../../docs/contrat/exemples/).
- API locale : `http://localhost:8000/docs` pour tester chaque endpoint à la main.

## Modèles de floutage (`public/models/`, non versionnés)

- **Visages** : MediaPipe Face Detector (BlazeFace short range, Apache 2.0). Récupérer le fichier
  `.tflite` depuis la documentation officielle MediaPipe « Face Detector » (section modèles).
- **Plaques** : choisir un détecteur sous **licence permissive**. ⚠️ Les poids Ultralytics YOLO sont sous
  AGPL-3.0, incompatible avec la licence MIT du projet.
- Noter la source, la version et la licence de chaque modèle dans `public/models/README.md`.

## Avant de dire « fini »

Cocher la liste de la section 10 du contrat (« Tests d'acceptation »).

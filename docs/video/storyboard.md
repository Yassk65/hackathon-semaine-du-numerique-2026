# Vidéo de démonstration (3 min) — storyboard et fabrication

Script de voix off et légendes : [`narration.json`](narration.json) (source unique). Les durées sont des cibles ;
le montage accélère un écran trop long (indiqué dans la console) et prolonge la dernière image s'il est trop court.

| Temps | Segment | Écran | Ce qu'on voit |
|---|---|---|---|
| 0:00–0:13 | `01_intro` | carton | Titre, sous-titre « Signaler · vérifier · planifier · simuler · décider » |
| 0:13–0:43 | `02_pwa` | PWA (vue mobile, **hors ligne**) | Signaler → photo de rue : visages, personnes, véhicules et plaques masqués sur le téléphone → catégorie, volume, note → « en attente du réseau » → retour du réseau, envoi |
| 0:43–1:01 | `03_carte` | Carte des dépôts | Signalements par statut et par origine (contour violet = synthétique) |
| 1:01–1:21 | `04_laabal` | Vérifier les signalements | File Laabal, filtre « Suspects » : motifs des pièges ; décision humaine obligatoire |
| 1:21–1:47 | `05_plan` | Tournées de collecte | Points de regroupement, tournées par camion, panneau du plan : demande « N bâtiments Google Open Buildings », contrôles de cohérence |
| 1:47–2:25 | `06_epreuve` | Événements en direct | +5 bennes en panne, saison des pluies, quartier dessiné (4 clics) → recalcul → contrôles verts, besoins non servis avec raison |
| 2:25–2:45 | `07_simulation` | Simuler la collecte | Simulation 90 jours × 5 tirages, courbes P10–P90 |
| 2:45–3:00 | `08_fin` | Jeu ouvert | Inventaire du jeu GeoJSON validé, `datapackage.json` |

## Fabrication (Windows)

Sur une **base propre** (`.\demo.ps1 -Reinitialiser`, après sauvegarde de `data\ouaga.sqlite*`), avec la plateforme
(:8000), le tableau de bord (:5173), le backend PWA (:8001) et la PWA (:4173) lancés :

```powershell
powershell -ExecutionPolicy Bypass -File data\prepare\video\narration.ps1   # voix « Hortense » → livrables\video\audio
node data\prepare\video\enregistrer.mjs                                      # écrans → livrables\video\brut (+ captures)
powershell -ExecutionPolicy Bypass -File data\prepare\video\monter.ps1      # → livrables\demo-3min.mp4 + .srt
```

- **Vrai téléphone** : filmer la séquence PWA (mode avion, photo, enregistrement, retour du réseau) et déposer
  `docs\video\telephone.mp4` : `monter.ps1` l'utilise à la place de la vue mobile simulée.
- **Voix humaine** : réenregistrer chaque segment sous le même nom dans `livrables\video\audio\<id>.wav`, puis relancer
  `monter.ps1` seulement.
- Les captures d'écran (`livrables\video\captures\`) illustrent le rapport final.

# Image de test `scene.jpg`

Utilisée uniquement par le scénario e2e (jamais servie par l'application). Composée par
`make_fixture.py` à partir de :

- Rue de Ouagadougou : [File:Ouagadougou-bf (1).JPG](https://commons.wikimedia.org/wiki/File:Ouagadougou-bf_(1).JPG),
  auteur Soman, **domaine public** (Wikimedia Commons).
- Visage en médaillon : `portrait.jpg`, image de test du projet MediaPipe
  (`storage.googleapis.com/mediapipe-assets`, licence Apache 2.0) ; portrait officiel du gouvernement
  américain, domaine public.

Le script y ajoute des métadonnées EXIF factices (appareil, date, GPS) pour vérifier qu'elles ne
survivent ni dans IndexedDB ni côté serveur.

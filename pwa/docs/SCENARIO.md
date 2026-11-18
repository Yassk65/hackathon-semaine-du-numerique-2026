# Scénario d'acceptation

Deux façons de le dérouler :

- **Automatique** (Chrome de bureau, profil mobile 390×844) : backend (`python run.py --seed`)
  et `pnpm demo` lancés, puis `pnpm e2e` dans `frontend/`. Le script pilote Chrome, coupe le
  réseau, inspecte IndexedDB et la base SQLite du serveur.
- **Manuel sur téléphone Android** : voir README, « Tester sur un téléphone Android ».

## Résultat de la dernière exécution automatique

```
✔ 1. Connexion en ligne de agent1 (PBKDF2 ≈2 000 000 itérations, mot de passe non stocké)
✔ 2. « Prêt hors ligne » : 10 fichiers d'app précachés + WASM et 2 modèles en cache
✔ 3. Mode avion, réouverture : déverrouillage par mot de passe sans réseau
✔ 4. GPS hors ligne : précision ±8 m affichée, recherche arrêtée (≤ 15 m)
✔ 5. Import d'une photo de la galerie : floutage identique, avertissement affiché
✔ 6. Photo floutée hors ligne (18 zone(s) masquée(s) : 1 visage(s) · 9 personne(s) · 7 véhicule(s) · 1 plaque(s)) + 1 zone manuelle, aperçu validé
✔ 7. Signalement enregistré localement, état « en attente » (hors ligne)
✔ 8. Après fermeture/réouverture hors ligne, le signalement est toujours là
✔ 9. IndexedDB : seule la photo floutée (1280×960, 117 Ko, sans EXIF) est stockée
✔ 10. Retour du réseau : synchro automatique, état « Synchronisé »
✔ 11. Synchro rejouée 3 fois : une seule ligne côté serveur
✔ 12. Coupure réseau pendant l'envoi (« Réseau indisponible ») puis nouvel essai : toujours une seule ligne
✔ 13. Serveur : agent agent1, appareil, dates client/serveur, position ±8 m
✔ 14. Serveur : photo floutée 1280×960 sans EXIF (segments : APP0), blob local supprimé
✔ 15. Réseau : seul envoi d'image = photo floutée (empreinte vérifiée par le serveur), original jamais envoyé
✔ 16. Background Sync : rapport envoyé par le service worker, app fermée
✔ 17. 5 mauvais mots de passe : écran de déverrouillage verrouillé
Scénario complet : 17 étapes validées.
```

Autres scripts :

- `pnpm e2e:update` : version installée avec un signalement en attente → nouvelle version publiée →
  bannière « Mettre à jour » → rechargement → session et signalement conservés.
- `pnpm e2e:loader` : débit bridé à 2 Mo/s et coupure pendant le WASM → barre de progression dès
  l'écran de connexion, message « Mode hors ligne incomplet », reprise sans retélécharger les
  fichiers déjà reçus, 4/4 fichiers en cache.
- `node e2e/no-models.mjs` : modèles jamais téléchargés, photo hors ligne → aperçu immédiat, message
  clair, plaque masquée, signalement enregistré.
- `pnpm e2e:camera` : caméra intégrée (caméra simulée par Chrome qui filme `scene.jpg`) → photo prise
  sans quitter l'app, visage et véhicules masqués, caméra coupée ; puis galerie ouverte et onglet
  fermé brutalement (comme Android) → réouverture directement sur le signalement, saisie, photo
  floutée et GPS restaurés, sans mot de passe ; enfin fermeture normale → mot de passe exigé.

L'image de test (`frontend/e2e/fixtures/scene.jpg`) contient un visage, deux motos avec leurs
conducteurs et des métadonnées EXIF factices (appareil, date, GPS).

## Critères, pas à pas (téléphone)

| # | Critère | Comment le vérifier | Vérifié automatiquement par |
|---|---|---|---|
| 1 | Connexion en ligne d'un agent test | Ouvrir l'app, `agent1` / `laabal2026`, « Se connecter ». Le message « Préparation du mode hors ligne… » correspond au calcul PBKDF2 (~0,5–0,8 s). | étape 1 |
| 2 | Mode avion, fermeture complète, réouverture, déverrouillage sans réseau | Mode avion, fermer l'app (carte des apps récentes), la rouvrir : écran « Application verrouillée », badge « Hors ligne ». Saisir le mot de passe. | étapes 2–3 |
| 3 | Signalement : GPS avec précision, photo floutée modifiable, état « en attente » | « Signaler » : la précision s'affiche en direct (« ±8 m »). Photographier une scène avec un visage et un véhicule : rectangle opaque sur le visage, pixellisation des personnes/véhicules. Glisser le doigt pour ajouter une zone, toucher une zone pour la retirer. « Valider la photo », type, volume, « Enregistrer ». La liste affiche « Hors ligne – en attente du réseau ». | étapes 4–6 |
| 4 | Fermeture/réouverture : le signalement est toujours là | Fermer, rouvrir, déverrouiller, « Mes signalements ». | étape 7 |
| 5 | Retour du réseau : synchro auto, « Synchronisé », une seule ligne même rejouée | Couper le mode avion : l'état passe à « Synchronisé » sans action. Sur le serveur : `python scripts/inspect_report.py --last` → `rows_with_this_id: 1`. Pour la coupure au milieu : activer le mode avion juste après avoir touché « Envoyer maintenant », puis le couper. | étapes 9–11 |
| 6 | Serveur : agent du jeton, appareil, deux dates, position et précision, photo sans EXIF | `inspect_report.py --last` : `agent_username`, `device_id`, `created_at_client` ≠ `received_at`, `lat/lon/accuracy_m`, `position_timestamp`, `photo.exif_tags: 0`. Avec exiftool : `exiftool backend/data/photos/<id>.jpg` ne montre ni Make, ni Model, ni GPS. | étapes 12–13 |
| 7 | L'original n'existe ni dans IndexedDB ni dans le réseau | DevTools distants (`chrome://inspect`) → Application → IndexedDB → `laabal` : `photos` ne contient qu'un blob de 1280 px max, déjà flouté, supprimé après synchro. Network → filtre `/api` : un seul `PUT …/photo` dont la taille = `sizeBytes` de la photo floutée ; aucune autre requête volumineuse. | étapes 8 et 14 |
| 8 | 5 mauvais mots de passe verrouillent l'écran | Icône 🔒, puis 5 mots de passe faux : « Trop d'essais incorrects. Réessayez dans 30 s », champ désactivé. Au-delà, 60 s, 120 s… ; au 10e échec, reconnexion en ligne obligatoire. | étape 16 (+ tests Vitest) |

## Cas dégradés à essayer à la main

- GPS refusé (réglages du site → Position → Bloquer) : « GPS refusé », enregistrement possible,
  position « à corriger », drapeau serveur `position_absente`.
- Modèles indisponibles (ex. supprimer le cache du site puis passer hors ligne avant la 1re photo) :
  « Détection automatique indisponible », masque manuel seul (`autoFailed: true`).
- Compte désactivé pendant que l'agent est hors ligne :
  `python scripts/create_agent.py disable --username agent1`, puis retour du réseau : session
  effacée, écran de connexion « Ce compte a été désactivé… », signalements conservés en attente.
- Deuxième agent sur le même téléphone : « Changer d'agent » sur l'écran verrouillé. Les signalements
  du premier restent en file et partent avec ses propres jetons.

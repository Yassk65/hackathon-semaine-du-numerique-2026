# Relier la PWA déployée à la plateforme

**Objectif.** Les signalements envoyés depuis la PWA déployée (`https://test-convergence-till-lucky.trycloudflare.com`) apparaissent dans la **File Laabal** du tableau de bord. Les décisions Laabal reviennent ensuite à l'agent, dans « Mes signalements ».

```
Téléphone ──► PWA déployée (son backend, laabal.db)
                    ▲  GET  /api/pont/reports           (toutes les 10 s)
                    │  GET  /api/pont/reports/{id}/photo
                    │  POST /api/pont/statuts            (statuts + décisions Laabal)
              Plateforme (:8000) ──► File Laabal, plan, simulation
```

- C'est la plateforme qui **appelle** la PWA : la PWA n'a pas besoin de joindre la plateforme.
- Les routes sont protégées par une **clé partagée** (en-tête `X-Pont-Cle`).
- Sans la clé, les routes répondent 404 : rien n'est exposé.
- Le nom et l'identifiant de l'agent ne sortent jamais de la PWA.

## Côté PWA (le collègue), 3 étapes

**1. Récupérer le code du pont.** Les fichiers concernés :
- `backend/app/pont.py` (nouveau) ;
- 3 lignes dans `config.py` et 2 dans `main.py` ;
- `tests/test_pont.py` (nouveau) ;
- `.env.example`.

Le plus simple est d'appliquer le patch :

```powershell
git apply docs/pont_pwa_backend.patch          # si le dépôt contient le dossier pwa/
git apply -p2 docs/pont_pwa_backend.patch      # si backend/ est à la racine du dépôt
```

**2. Ajouter la clé dans `backend/.env`.**

```
PONT_CLE=<la valeur OUAGA_PWA_CLE du fichier data/pont_pwa.env de la plateforme>
```

- La clé se transmet en privé (message direct), **jamais dans Git**.
- 24 caractères minimum.

**3. Redémarrer le backend PWA.**
- Le tunnel Cloudflare et le frontend ne changent pas.
- Pour vérifier les tests : `cd backend; .venv\Scripts\python -m pytest -q`.

## Côté plateforme (déjà fait)

- `data/pont_pwa.env` (non versionné) contient `OUAGA_PWA_URL` et `OUAGA_PWA_CLE`. Les variables d'environnement du même nom passent devant.
- La synchronisation automatique tourne toutes les 10 s quand la plateforme est lancée avec `OUAGA_PONT_PWA_AUTO=10`, ce que fait `demo.ps1`.
- Pour vérifier, une fois connecté au tableau de bord : `GET /api/pont-pwa/etat` doit afficher `mode: http` et `derniere_erreur: null`.

**Messages d'erreur possibles :**

| Message | Cause | Que faire |
|---|---|---|
| « pont désactivé côté PWA » | 404 : patch pas appliqué, ou `PONT_CLE` absente | Appliquer le patch, régler `PONT_CLE`, redémarrer le backend PWA |
| « clé refusée » | 401 : les deux clés diffèrent | Recopier la même valeur des deux côtés |
| Erreur réseau | Le tunnel Cloudflare a changé d'adresse : c'est le cas de chaque `trycloudflare.com` au redémarrage | Mettre la nouvelle URL dans `data/pont_pwa.env` |

**Revenir au mode local** (PWA sur la même machine) : supprimer ou renommer `data/pont_pwa.env`.

## Limites honnêtes

- Une adresse `trycloudflare.com` est **temporaire** : elle change à chaque relance du tunnel. Pour le jury, il faut garder le tunnel ouvert ou mettre à jour l'URL juste avant.
- Les photos voyagent déjà floutées et réencodées sans EXIF. La plateforme recalcule l'empreinte de chaque photo à la réception.

"""Comptes, sessions et rôles de la plateforme (tableau de bord et API).

- Mots de passe : scrypt (bibliothèque standard), sel aléatoire, comparaison à temps constant.
- Sessions : jeton aléatoire opaque (32 octets) ; seule son empreinte SHA-256 est stockée ; durée 12 h ;
  révocable (déconnexion, désactivation du compte).
- Blocage : 5 échecs en 10 min pour un identifiant → connexion refusée 10 min (HTTP 429).
- Rôles : lecture < laabal / mairie < admin. Les règles d'accès sont regroupées dans REGLES (une seule
  table à relire) ; une route absente des règles n'est permise qu'à l'admin (refus par défaut).

La PWA terrain garde sa propre authentification d'agents (pwa/backend) ; le contrat public
d'envoi de signalements (docs/CONTRAT_PWA_API.md) reste ouvert, comme les données ouvertes.

    python -m app.auth demo                      # comptes de démo (mots de passe dans data/comptes_demo.txt)
    python -m app.auth creer --identifiant awa --nom "Awa K." --role laabal
    python -m app.auth lister
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

ROLES = ("lecture", "laabal", "mairie", "admin")
DUREE_SESSION = timedelta(hours=12)
ECHECS_MAX, FENETRE_ECHECS = 5, timedelta(minutes=10)
SCRYPT = {"n": 2**14, "r": 8, "p": 1}

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateurs (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  identifiant   TEXT NOT NULL UNIQUE COLLATE NOCASE,
  nom           TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('lecture', 'laabal', 'mairie', 'admin')),
  hash_mdp      TEXT NOT NULL,
  actif         INTEGER NOT NULL DEFAULT 1,
  cree_le       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  empreinte     TEXT PRIMARY KEY,            -- SHA-256 du jeton (le jeton lui-même n'est jamais stocké)
  utilisateur   INTEGER NOT NULL REFERENCES utilisateurs(id),
  cree_le       TEXT NOT NULL,
  expire_le     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS echecs_connexion (
  identifiant   TEXT NOT NULL COLLATE NOCASE,
  le            TEXT NOT NULL
);
"""

# ------------------------------------------------------------------------------------- règles d'accès
# (méthodes, motif de chemin) → rôles autorisés. Première règle correspondante appliquée.
PUBLIC: list[tuple[set[str], str]] = [
    ({"GET"}, r"/api/sante"),
    ({"POST"}, r"/api/auth/connexion"),
    ({"GET"}, r"/api/terrain/config"),
    ({"POST"}, r"/api/signalements"),                    # contrat PWA v1 (appareils anonymes)
    ({"POST"}, r"/api/signalements/lot"),
    ({"PUT"}, r"/api/signalements/[^/]+/photo"),
    ({"GET"}, r"/api/signalements/[0-9a-fA-F-]{36}"),   # statut d'un signalement par son UUID
    ({"GET"}, r"/api/signalements"),                     # statuts d'un appareil (?appareil=UUID)
    ({"GET"}, r"/api/fond/carte\.geojson"),
    ({"GET"}, r"/api/export/.+"),                        # données ouvertes
]
TOUS = set(ROLES)
REGLES: list[tuple[set[str], str, set[str]]] = [
    ({"GET", "POST"}, r"/api/auth/(moi|deconnexion)", TOUS),
    ({"GET", "POST", "PATCH", "DELETE"}, r"/api/utilisateurs(/.*)?", {"admin"}),
    ({"POST"}, r"/api/signalements/[^/]+/decision", {"laabal", "admin"}),
    ({"POST"}, r"/api/import(/intelligent)?", {"laabal", "mairie", "admin"}),
    ({"POST"}, r"/api/import/intelligent/vider", {"mairie", "admin"}),
    ({"POST"}, r"/api/plan/calculer", {"mairie", "admin"}),
    ({"POST"}, r"/api/plan/comparer-algorithmes", {"mairie", "admin"}),
    ({"PUT", "DELETE"}, r"/api/parametres/reglages", {"mairie", "admin"}),
    ({"POST"}, r"/api/pont-pwa/synchroniser", {"mairie", "admin"}),
    ({"POST"}, r"/api/ia/prediction/entrainer", {"mairie", "admin"}),
    ({"POST"}, r"/api/ia/bandit/entrainer", {"mairie", "admin"}),
    ({"POST"}, r"/api/ia/calibration", {"mairie", "admin"}),
    # Calculs sans écriture en base : ouverts à tous les comptes (le jury peut les jouer).
    ({"POST"}, r"/api/simulation(/geojson)?", TOUS),
    ({"POST"}, r"/api/simulations/run", TOUS),
    ({"POST"}, r"/api/ia/console", TOUS),  # aperçu seulement : rien n'est écrit
    ({"POST"}, r"/api/ia/arbitrage", TOUS),
    ({"GET"}, r"/api/.*", TOUS),
]


def est_public(methode: str, chemin: str) -> bool:
    return any(methode in m and re.fullmatch(motif, chemin) for m, motif in PUBLIC)


def roles_autorises(methode: str, chemin: str) -> set[str]:
    for methodes, motif, roles in REGLES:
        if methode in methodes and re.fullmatch(motif, chemin):
            return roles
    return {"admin"}  # refus par défaut : une route non prévue n'est ouverte qu'à l'admin


# ------------------------------------------------------------------------------------- mots de passe


def hacher(mot_de_passe: str) -> str:
    sel = secrets.token_bytes(16)
    h = hashlib.scrypt(mot_de_passe.encode(), salt=sel, dklen=32, **SCRYPT)
    return "scrypt${n}${r}${p}${sel}${h}".format(**SCRYPT, sel=base64.b64encode(sel).decode(),
                                                   h=base64.b64encode(h).decode())


def verifier(mot_de_passe: str, stocke: str) -> bool:
    try:
        _, n, r, p, sel, h = stocke.split("$")
        calcule = hashlib.scrypt(mot_de_passe.encode(), salt=base64.b64decode(sel), dklen=32, n=int(n), r=int(r),
                                 p=int(p))
        return hmac.compare_digest(calcule, base64.b64decode(h))
    except (ValueError, TypeError):
        return False


def valider_mot_de_passe(mot_de_passe: str) -> None:
    if len(mot_de_passe) < 10:
        raise ValueError("Le mot de passe doit contenir au moins 10 caractères")


# ------------------------------------------------------------------------------------- comptes


def initialiser(cx: sqlite3.Connection) -> None:
    cx.executescript(SCHEMA)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def public(u: sqlite3.Row | dict) -> dict[str, Any]:
    return {"id": u["id"], "identifiant": u["identifiant"], "nom": u["nom"], "role": u["role"],
            "actif": bool(u["actif"])}


def creer(cx: sqlite3.Connection, identifiant: str, nom: str, role: str, mot_de_passe: str) -> dict:
    if role not in ROLES:
        raise ValueError(f"Rôle inconnu : {role}")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{3,40}", identifiant):
        raise ValueError("Identifiant : 3 à 40 caractères (lettres, chiffres, . _ -)")
    valider_mot_de_passe(mot_de_passe)
    try:
        cx.execute("INSERT INTO utilisateurs (identifiant, nom, role, hash_mdp, cree_le) VALUES (?,?,?,?,?)",
                   (identifiant, nom.strip()[:80] or identifiant, role, hacher(mot_de_passe), _iso(datetime.now(UTC))))
    except sqlite3.IntegrityError as e:
        raise ValueError("Cet identifiant existe déjà") from e
    return public(cx.execute("SELECT * FROM utilisateurs WHERE identifiant = ?", (identifiant,)).fetchone())


def modifier(cx: sqlite3.Connection, uid: int, role: str | None = None, actif: bool | None = None,
             mot_de_passe: str | None = None, nom: str | None = None) -> dict:
    u = cx.execute("SELECT * FROM utilisateurs WHERE id = ?", (uid,)).fetchone()
    if not u:
        raise LookupError("Compte inconnu")
    if role is not None and role not in ROLES:
        raise ValueError(f"Rôle inconnu : {role}")
    retire_admin = u["role"] == "admin" and ((role is not None and role != "admin") or actif is False)
    if retire_admin and cx.execute("SELECT COUNT(*) FROM utilisateurs WHERE role = 'admin' AND actif = 1").fetchone()[0] <= 1:
        raise ValueError("Impossible : ce serait le dernier administrateur actif")
    if mot_de_passe is not None:
        valider_mot_de_passe(mot_de_passe)
        cx.execute("UPDATE utilisateurs SET hash_mdp = ? WHERE id = ?", (hacher(mot_de_passe), uid))
    if role is not None:
        cx.execute("UPDATE utilisateurs SET role = ? WHERE id = ?", (role, uid))
    if nom is not None:
        cx.execute("UPDATE utilisateurs SET nom = ? WHERE id = ?", (nom.strip()[:80] or u["identifiant"], uid))
    if actif is not None:
        cx.execute("UPDATE utilisateurs SET actif = ? WHERE id = ?", (int(actif), uid))
    if actif is False or mot_de_passe is not None or role is not None:  # droits changés : sessions révoquées
        cx.execute("DELETE FROM sessions WHERE utilisateur = ?", (uid,))
    return public(cx.execute("SELECT * FROM utilisateurs WHERE id = ?", (uid,)).fetchone())


def lister(cx: sqlite3.Connection) -> list[dict]:
    return [public(u) for u in cx.execute("SELECT * FROM utilisateurs ORDER BY role, identifiant")]


# ------------------------------------------------------------------------------------- sessions


class Bloque(Exception):
    pass


def connexion(cx: sqlite3.Connection, identifiant: str, mot_de_passe: str,
              maintenant: datetime | None = None) -> tuple[str, dict, str] | None:
    """Renvoie (jeton, utilisateur, expire_le) ou None. Lève Bloque après trop d'échecs."""
    maintenant = maintenant or datetime.now(UTC)
    depuis = _iso(maintenant - FENETRE_ECHECS)
    echecs = cx.execute("SELECT COUNT(*) FROM echecs_connexion WHERE identifiant = ? AND le > ?",
                        (identifiant, depuis)).fetchone()[0]
    if echecs >= ECHECS_MAX:
        raise Bloque("Trop d'essais : réessayez dans 10 minutes")
    u = cx.execute("SELECT * FROM utilisateurs WHERE identifiant = ?", (identifiant,)).fetchone()
    # Toujours un calcul scrypt, même si le compte n'existe pas (pas d'indice par le temps de réponse).
    ok = verifier(mot_de_passe, u["hash_mdp"] if u else hacher("leurre-temps-constant"))
    if not (u and ok and u["actif"]):
        cx.execute("INSERT INTO echecs_connexion (identifiant, le) VALUES (?, ?)", (identifiant, _iso(maintenant)))
        return None
    cx.execute("DELETE FROM echecs_connexion WHERE identifiant = ?", (identifiant,))
    jeton = secrets.token_urlsafe(32)
    expire = _iso(maintenant + DUREE_SESSION)
    cx.execute("INSERT INTO sessions (empreinte, utilisateur, cree_le, expire_le) VALUES (?,?,?,?)",
               (_empreinte(jeton), u["id"], _iso(maintenant), expire))
    cx.execute("DELETE FROM sessions WHERE expire_le < ?", (_iso(maintenant),))
    return jeton, public(u), expire


def utilisateur_du_jeton(cx: sqlite3.Connection, jeton: str, maintenant: datetime | None = None) -> dict | None:
    maintenant = maintenant or datetime.now(UTC)
    u = cx.execute(
        """SELECT u.* FROM sessions s JOIN utilisateurs u ON u.id = s.utilisateur
           WHERE s.empreinte = ? AND s.expire_le > ? AND u.actif = 1""",
        (_empreinte(jeton), _iso(maintenant))).fetchone()
    return public(u) if u else None


def deconnexion(cx: sqlite3.Connection, jeton: str) -> None:
    cx.execute("DELETE FROM sessions WHERE empreinte = ?", (_empreinte(jeton),))


def _empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


# ------------------------------------------------------------------------------------- démo / CLI

COMPTES_DEMO = [("admin", "Équipe projet", "admin"), ("mairie", "Direction de la propreté", "mairie"),
                ("laabal", "Brigade Laabal", "laabal"), ("jury", "Jury (lecture)", "lecture")]


def comptes_demo(cx: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """Crée (ou réinitialise) les comptes de démo avec des mots de passe aléatoires. Renvoie (identifiant, rôle, mdp)."""
    sortie = []
    for identifiant, nom, role in COMPTES_DEMO:
        mdp = secrets.token_urlsafe(9)
        existant = cx.execute("SELECT id FROM utilisateurs WHERE identifiant = ?", (identifiant,)).fetchone()
        if existant:
            modifier(cx, existant["id"], role=role, actif=True, mot_de_passe=mdp, nom=nom)
        else:
            creer(cx, identifiant, nom, role, mdp)
        sortie.append((identifiant, role, mdp))
    return sortie


def main() -> None:
    import argparse
    import getpass

    from app import config, db

    ap = argparse.ArgumentParser(description="Comptes de la plateforme")
    sous = ap.add_subparsers(dest="cmd", required=True)
    c = sous.add_parser("creer")
    c.add_argument("--identifiant", required=True)
    c.add_argument("--nom", default="")
    c.add_argument("--role", choices=ROLES, required=True)
    sous.add_parser("lister")
    sous.add_parser("demo")
    args = ap.parse_args()
    cx = db.connecter()
    initialiser(cx)
    if args.cmd == "creer":
        mdp = getpass.getpass("Mot de passe (10 caractères minimum) : ")
        print(creer(cx, args.identifiant, args.nom or args.identifiant, args.role, mdp))
    elif args.cmd == "lister":
        for u in lister(cx):
            print(u)
    else:
        comptes = comptes_demo(cx)
        fichier = config.DATA_DIR / "comptes_demo.txt"
        fichier.write_text("Comptes de démonstration (fichier local, non versionné)\n"
                           + "\n".join(f"{i:8s} {r:8s} {m}" for i, r, m in comptes) + "\n", encoding="utf-8")
        for i, r, m in comptes:
            print(f"{i:8s} ({r:7s}) : {m}")
        print(f"→ enregistrés dans {fichier}")


if __name__ == "__main__":
    main()

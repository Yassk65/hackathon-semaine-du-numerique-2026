"""Connexion des scripts de démo à la plateforme (authentification activée).

Identifiants pris dans OUAGA_IDENTIFIANT / OUAGA_MOT_DE_PASSE, sinon dans data/comptes_demo.txt
(créé par `python -m app.auth demo`, compte « admin »).
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parents[2]


def identifiants() -> tuple[str, str]:
    if os.environ.get("OUAGA_IDENTIFIANT") and os.environ.get("OUAGA_MOT_DE_PASSE"):
        return os.environ["OUAGA_IDENTIFIANT"], os.environ["OUAGA_MOT_DE_PASSE"]
    fichier = RACINE / "data" / "comptes_demo.txt"
    if fichier.exists():
        for ligne in fichier.read_text(encoding="utf-8").splitlines():
            morceaux = ligne.split()
            if len(morceaux) == 3 and morceaux[0] == "admin":
                return morceaux[0], morceaux[2]
    raise SystemExit("Pas d'identifiants : lancez `python -m app.auth demo` ou réglez OUAGA_IDENTIFIANT / OUAGA_MOT_DE_PASSE")


def client(url: str, timeout: float = 120) -> httpx.Client:
    """Client HTTP déjà connecté (ou tel quel si l'API tourne sans authentification)."""
    c = httpx.Client(base_url=url, timeout=timeout)
    moi = c.get("/api/auth/moi")
    if moi.status_code == 200:  # authentification désactivée (OUAGA_AUTH=0)
        return c
    identifiant, mot_de_passe = identifiants()
    r = c.post("/api/auth/connexion", json={"identifiant": identifiant, "mot_de_passe": mot_de_passe})
    r.raise_for_status()
    c.headers["Authorization"] = f"Bearer {r.json()['jeton']}"
    return c

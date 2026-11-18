"""Démonstration de bout en bout PWA terrain → plateforme → PWA (backends réels, en local).

Prérequis : backend PWA sur :8001 (`cd pwa/backend; $env:PORT=8001; .venv/Scripts/python run.py --seed`)
            et plateforme sur :8000 (`cd backend; .venv/Scripts/python -m uvicorn app.main:app --port 8000`).

    cd backend && .venv/Scripts/python ../data/prepare/demo_pont_pwa.py

Étapes : connexion agent1 (compte de démo de la PWA) → rapport GPS + photo floutée sur la PWA
→ synchronisation du pont → décision Laabal sur la plateforme → synchronisation → statut vu par l'agent.
"""

from __future__ import annotations

import hashlib
import io
import os
import time
import uuid

import httpx
from PIL import Image

PWA = os.environ.get("PWA_URL", "http://127.0.0.1:8001")
PLATEFORME = os.environ.get("PLATEFORME_URL", "http://127.0.0.1:8000")
AGENT, MOT_DE_PASSE = "agent1", os.environ.get("PWA_MOT_DE_PASSE", "laabal2026")  # compte de démo du dépôt PWA


def etape(texte: str) -> None:
    print(f"\n→ {texte}")


def main() -> None:
    appareil = str(uuid.uuid4())
    from connexion_plateforme import client

    plateforme = client(PLATEFORME)
    with httpx.Client(timeout=30) as http:
        etape("Connexion de l'agent sur la PWA")
        r = http.post(f"{PWA}/api/auth/login", json={"username": AGENT, "password": MOT_DE_PASSE, "deviceId": appareil})
        r.raise_for_status()
        jeton = r.json().get("accessToken") or r.json().get("access_token")
        entetes = {"Authorization": f"Bearer {jeton}"}

        etape("Signalement GPS + photo floutée, envoyé à la PWA")
        rid = str(uuid.uuid4())
        maintenant = int(time.time() * 1000)
        rapport = {
            "id": rid, "schemaVersion": 1, "deviceId": appareil, "createdAt": maintenant - 60_000,
            "category": "depotoir_sauvage", "volumeEstimate": "important", "note": "Tas au bord du caniveau",
            "lat": 12.3702, "lon": -1.5251, "accuracyM": 6.0, "positionTimestamp": maintenant - 60_000,
            "positionSource": "gps", "positionStatus": "ok",
        }
        tampon = io.BytesIO()
        Image.new("RGB", (320, 240), (110, 95, 70)).save(tampon, format="JPEG")
        photo = tampon.getvalue()
        rapport["photoSha256"] = hashlib.sha256(photo).hexdigest()
        r = http.post(f"{PWA}/api/reports", json=rapport, headers={**entetes, "Idempotency-Key": rid})
        print("  PWA :", r.status_code, r.json().get("status"), r.json().get("flags"))
        # La PWA réencode la photo : l'empreinte stockée est celle qu'elle a calculée.
        r = http.put(f"{PWA}/api/reports/{rid}/photo", content=photo,
                     headers={**entetes, "Content-Type": "image/jpeg", "X-Photo-Sha256": rapport["photoSha256"]})
        print("  photo PWA :", r.status_code)

        etape("Pont : PWA → plateforme")
        print(" ", plateforme.post("/api/pont-pwa/synchroniser").json())
        s = plateforme.get(f"/api/signalements/{rid}").json()
        print("  plateforme :", s["statut"], [m["code"] for m in s["motifs"]], "photo attendue :", s["photo_attendue"])

        etape("Décision Laabal sur la plateforme")
        r = plateforme.post(f"/api/signalements/{rid}/decision",
                      json={"decision": "confirmer", "motif": "Vu sur place (démo)", "equipe": "Laabal 2"})
        print("  ", r.status_code, r.json().get("statut"))

        etape("Pont : plateforme → PWA, puis l'agent consulte ses statuts")
        print(" ", plateforme.post("/api/pont-pwa/synchroniser").json())
        r = http.get(f"{PWA}/api/reports/status", params={"ids": rid}, headers=entetes)
        print("  vu par l'agent :", r.status_code, r.json())


if __name__ == "__main__":
    main()

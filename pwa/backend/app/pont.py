"""Pont vers la plateforme de planification (« Assainissement de Ouaga »).

La plateforme lit les rapports reçus ici, les fait passer par son circuit de vérification (file Laabal),
puis renvoie les statuts et décisions : l'agent les voit dans « Mes signalements » via /api/reports/status.

Désactivé tant que PONT_CLE n'est pas réglée (24 caractères minimum) : les routes répondent alors 404.
Accès : en-tête X-Pont-Cle, comparé en temps constant. Le nom et l'identifiant de l'agent ne sortent jamais.
"""

from __future__ import annotations

import hmac
import json
import sqlite3
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from .db import transaction
from .deps import get_conn

router = APIRouter(prefix="/api/pont", tags=["pont"])

STATUTS = {"recu", "a_verifier", "confirme", "fusionne", "rejete"}
CLE_MIN = 24
# Colonnes transmises : tout sauf agent_id (identité de l'agent) et photo_path (chemin serveur).
COLONNES = ("id", "device_id", "created_at_client", "received_at", "category", "volume_estimate", "note", "lat", "lon",
            "accuracy_m", "position_timestamp", "position_source", "position_status", "photo_sha256",
            "photo_received_at", "status", "flags")


def verifier_cle(request: Request, x_pont_cle: str | None = Header(default=None)) -> None:
    attendue = request.app.state.settings.pont_cle
    if not attendue or len(attendue) < CLE_MIN:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="pont_desactive")
    if not x_pont_cle or not hmac.compare_digest(x_pont_cle.encode(), attendue.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="cle_pont_invalide")


@router.get("/reports", dependencies=[Depends(verifier_cle)])
def lister(depuis: int = 0, limite: int = 1000, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    """Rapports reçus depuis `depuis` (ms, horloge serveur), du plus ancien au plus récent."""
    limite = max(1, min(limite, 5000))
    lignes = conn.execute(
        f"SELECT {', '.join(COLONNES)}, photo_path IS NOT NULL AS photo_disponible FROM reports "
        "WHERE received_at >= ? ORDER BY received_at LIMIT ?", (depuis, limite)).fetchall()
    rapports = []
    for r in lignes:
        d = {k: r[k] for k in COLONNES}
        d["flags"] = json.loads(d["flags"] or "[]")
        d["photo_disponible"] = bool(r["photo_disponible"])
        rapports.append(d)
    return {"reports": rapports}


@router.get("/reports/{report_id}/photo", dependencies=[Depends(verifier_cle)])
def photo(report_id: UUID, request: Request, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    """Photo floutée et réencodée (sans EXIF), telle que stockée à la réception."""
    r = conn.execute("SELECT photo_path FROM reports WHERE id = ?", (str(report_id),)).fetchone()
    if r is None or not r["photo_path"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="photo_absente")
    fichier = request.app.state.settings.photos_dir / Path(r["photo_path"]).name
    if not fichier.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="photo_absente")
    return Response(fichier.read_bytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


class Decision(BaseModel):
    team: str = Field(min_length=1, max_length=120)
    decided_at: int = Field(ge=0)
    decision: str = Field(min_length=1, max_length=40)
    reason: str | None = Field(default=None, max_length=1000)


class Statut(BaseModel):
    id: UUID
    status: str
    decision: Decision | None = None


class Statuts(BaseModel):
    statuts: list[Statut] = Field(max_length=2000)


@router.post("/statuts", dependencies=[Depends(verifier_cle)])
def ecrire_statuts(corps: Statuts, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    """Statuts et décisions Laabal décidés sur la plateforme → visibles par l'agent. Idempotent."""
    mis_a_jour, inconnus = 0, []
    with transaction(conn):
        for s in corps.statuts:
            if s.status not in STATUTS:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"statut inconnu : {s.status}")
            rid = str(s.id)
            if conn.execute("UPDATE reports SET status = ? WHERE id = ?", (s.status, rid)).rowcount == 0:
                inconnus.append(rid)
                continue
            mis_a_jour += 1
            d = s.decision
            if d and not conn.execute("SELECT 1 FROM report_decisions WHERE report_id = ? AND decided_at = ?",
                                      (rid, d.decided_at)).fetchone():
                conn.execute("INSERT INTO report_decisions (report_id, team, decided_at, decision, reason) "
                             "VALUES (?,?,?,?,?)", (rid, d.team, d.decided_at, d.decision, d.reason))
    return {"mis_a_jour": mis_a_jour, "inconnus": inconnus}

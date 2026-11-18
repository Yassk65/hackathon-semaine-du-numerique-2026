"""Décisions de la brigade Laabal : seule voie vers `confirme`, `fusionne` ou `rejete` manuel.

Le journal `decisions` est en ajout seul : on n'efface ni ne réécrit jamais une décision.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.domain import StatutSignalement as S

TypeDecision = Literal["confirmer", "fusionner", "rejeter", "remettre_a_verifier"]

TRANSITIONS: dict[TypeDecision, tuple[set[str], S]] = {
    "confirmer": ({S.A_VERIFIER}, S.CONFIRME),
    "rejeter": ({S.A_VERIFIER, S.CONFIRME}, S.REJETE),
    "fusionner": ({S.A_VERIFIER}, S.FUSIONNE),
    "remettre_a_verifier": ({S.CONFIRME, S.REJETE, S.FUSIONNE}, S.A_VERIFIER),
}


class Decision(BaseModel):
    decision: TypeDecision
    motif: str = Field(..., min_length=3, max_length=300)
    equipe: str = Field(..., min_length=1, max_length=60)
    cible_id: str | None = Field(None, description="Obligatoire pour « fusionner » : le dossier qui absorbe celui-ci.")


class ErreurDecision(ValueError):
    def __init__(self, http: int, message: str) -> None:
        super().__init__(message)
        self.http = http


def decider(cx: sqlite3.Connection, id_: str, d: Decision, maintenant: datetime | None = None) -> dict:
    maintenant = maintenant or datetime.now(UTC)
    ligne = cx.execute("SELECT statut FROM signalements WHERE id = ?", (id_,)).fetchone()
    if not ligne:
        raise ErreurDecision(404, "Signalement inconnu")
    depuis, vers = TRANSITIONS[d.decision]
    if ligne["statut"] not in {s.value for s in depuis}:
        raise ErreurDecision(409, f"« {d.decision} » impossible depuis le statut « {ligne['statut']} »")
    if d.decision == "fusionner":
        if not d.cible_id or d.cible_id == id_:
            raise ErreurDecision(422, "Fusion : cible_id obligatoire et différente du dossier")
        cible = cx.execute("SELECT statut FROM signalements WHERE id = ?", (d.cible_id,)).fetchone()
        if not cible or cible["statut"] not in (S.A_VERIFIER.value, S.CONFIRME.value):
            raise ErreurDecision(422, "Fusion : la cible doit exister et être à vérifier ou confirmée")

    quand = maintenant.astimezone(UTC).isoformat().replace("+00:00", "Z")
    cx.execute("BEGIN")
    cx.execute(
        "INSERT INTO decisions (signalement_id, decision, motif, cible_id, equipe, decide_le) VALUES (?,?,?,?,?,?)",
        (id_, d.decision, d.motif, d.cible_id, d.equipe, quand),
    )
    cx.execute(
        "UPDATE signalements SET statut = ?, fusionne_dans = ? WHERE id = ?",
        (vers.value, d.cible_id if d.decision == "fusionner" else None, id_),
    )
    cx.execute("COMMIT")
    return {"id": id_, "statut": vers.value, "historique": historique(cx, id_)}


def historique(cx: sqlite3.Connection, id_: str) -> list[dict]:
    return [dict(r) for r in cx.execute(
        "SELECT decision, motif, cible_id, equipe, decide_le FROM decisions WHERE signalement_id = ? ORDER BY id",
        (id_,),
    )]

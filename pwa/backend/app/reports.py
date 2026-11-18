"""Réception idempotente des rapports terrain."""

from __future__ import annotations

import json
import math
import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status

from .db import now_ms, transaction
from .deps import CurrentAgent, current_agent, get_conn
from .schemas import ReportIn
from .zone import Zone, haversine_m

router = APIRouter(prefix="/api/reports", tags=["reports"])

DUP_RADIUS_M = 30.0
DUP_WINDOW_MS = 24 * 3600 * 1000
LOW_ACCURACY_M = 50.0
CLOCK_SKEW_FLAG_MS = 5 * 60 * 1000


def serialize_report(row: sqlite3.Row, duplicate: bool = False) -> dict:
    return {
        "id": row["id"],
        "agentId": row["agent_id"],
        "deviceId": row["device_id"],
        "status": row["status"],
        "flags": json.loads(row["flags"] or "[]"),
        "createdAtClient": row["created_at_client"],
        "receivedAt": row["received_at"],
        "photoReceived": row["photo_path"] is not None,
        "duplicate": duplicate,
    }


def _probable_duplicate(conn: sqlite3.Connection, p: ReportIn, rid: str) -> bool:
    assert p.lat is not None and p.lon is not None
    dlat = (DUP_RADIUS_M / 111_320.0) * 1.5
    dlon = dlat / max(math.cos(math.radians(p.lat)), 0.01)
    rows = conn.execute(
        """
        SELECT lat, lon FROM reports
        WHERE category = ? AND id <> ? AND lat IS NOT NULL
          AND created_at_client BETWEEN ? AND ?
          AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?
        """,
        (
            p.category,
            rid,
            p.created_at - DUP_WINDOW_MS,
            p.created_at + DUP_WINDOW_MS,
            p.lat - dlat,
            p.lat + dlat,
            p.lon - dlon,
            p.lon + dlon,
        ),
    ).fetchall()
    return any(haversine_m(p.lat, p.lon, r["lat"], r["lon"]) <= DUP_RADIUS_M for r in rows)


def compute_flags(conn: sqlite3.Connection, p: ReportIn, rid: str, agent: CurrentAgent, now: int, zone: Zone | None) -> list[str]:
    """Drapeaux posés sans rejeter le rapport."""
    flags: list[str] = []
    if p.lat is None or p.lon is None:
        flags.append("position_absente")
    else:
        if zone is not None and not zone.contains(p.lat, p.lon):
            flags.append("hors_zone")
        if p.accuracy_m is not None and p.accuracy_m > LOW_ACCURACY_M:
            flags.append("precision_faible")
        if _probable_duplicate(conn, p, rid):
            flags.append("doublon_probable")
    if p.created_at > now + CLOCK_SKEW_FLAG_MS:
        flags.append("horloge_decalee")
    if str(p.device_id) != agent.device_id:
        flags.append("appareil_different")
    return flags


@router.post("", status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportIn,
    request: Request,
    response: Response,
    agent: CurrentAgent = Depends(current_agent),
    conn: sqlite3.Connection = Depends(get_conn),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    rid = str(payload.id)
    if idempotency_key is not None and idempotency_key.strip().lower() != rid:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Idempotency-Key différent de l'id du rapport")
    # Ne jamais faire confiance à l'agentId du corps : l'identité vient du jeton.
    if payload.agent_id is not None and payload.agent_id != agent.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="agentId du corps différent de l'agent authentifié")

    now = now_ms()
    zone: Zone | None = request.app.state.zone
    with transaction(conn):
        flags = compute_flags(conn, payload, rid, agent, now, zone)
        cur = conn.execute(
            """
            INSERT INTO reports (
              id, agent_id, device_id, created_at_client, received_at, category, volume_estimate, note,
              lat, lon, accuracy_m, position_timestamp, position_source, position_status, photo_sha256, flags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (
                rid,
                agent.id,
                agent.device_id,
                payload.created_at,
                now,
                payload.category,
                payload.volume_estimate,
                payload.note,
                payload.lat,
                payload.lon,
                payload.accuracy_m,
                payload.position_timestamp,
                payload.position_source,
                payload.position_status,
                payload.photo_sha256,
                json.dumps(flags),
            ),
        )
        created = cur.rowcount == 1
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (rid,)).fetchone()

    if row["agent_id"] != agent.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="cet id de rapport appartient à un autre agent")
    if not created:
        # Rejeu : même résultat, aucune nouvelle ligne.
        response.status_code = status.HTTP_200_OK
    return serialize_report(row, duplicate=not created)

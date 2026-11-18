"""Authentification des agents : login (Argon2id) et rotation des refresh tokens."""

from __future__ import annotations

import math
import sqlite3
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .config import Settings
from .db import now_ms, transaction
from .deps import get_conn
from .schemas import LoginIn, RefreshIn
from .security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    new_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Rejeu toléré d'un refresh token déjà tourné (réponse perdue sur un réseau instable).
REFRESH_REUSE_GRACE_MS = 120_000


def _issue_tokens(conn: sqlite3.Connection, settings: Settings, agent: sqlite3.Row, device_id: str, now: int) -> dict:
    access = create_access_token(settings.jwt_secret, agent["id"], device_id, agent["role"], now // 1000, settings.access_ttl_s)
    refresh = new_refresh_token()
    refresh_id = str(uuid.uuid4())
    refresh_exp = now + settings.refresh_ttl_s * 1000
    conn.execute(
        "INSERT INTO refresh_tokens (id, agent_id, device_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (refresh_id, agent["id"], device_id, hash_refresh_token(refresh), refresh_exp, now),
    )
    return {
        "_refreshId": refresh_id,
        "agentId": agent["id"],
        "username": agent["username"],
        "displayName": agent["display_name"],
        "role": agent["role"],
        "accessToken": access,
        "accessExpiresAt": (now // 1000 + settings.access_ttl_s) * 1000,
        "refreshToken": refresh,
        "refreshExpiresAt": refresh_exp,
        "serverTime": now,
    }


def _public(tokens: dict) -> dict:
    return {k: v for k, v in tokens.items() if not k.startswith("_")}


def _touch_device(conn: sqlite3.Connection, device_id: str, agent_id: str, now: int) -> None:
    conn.execute(
        "INSERT INTO devices (id, agent_id, first_seen_at, last_seen_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(id, agent_id) DO UPDATE SET last_seen_at = excluded.last_seen_at",
        (device_id, agent_id, now, now),
    )


@router.post("/login")
def login(payload: LoginIn, request: Request, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    settings: Settings = request.app.state.settings
    limiter = request.app.state.login_limiter
    ip = request.client.host if request.client else "inconnue"
    username = payload.username.strip().lower()

    wait = limiter.retry_after(ip, username)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="trop_de_tentatives",
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )
    limiter.hit_ip(ip)

    row = conn.execute("SELECT * FROM agents WHERE username = ?", (username,)).fetchone()
    if not verify_password(row["password_hash"] if row else None, payload.password):
        limiter.fail_user(username)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="identifiants_invalides")
    assert row is not None
    if not row["active"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="agent_desactive")
    limiter.reset_user(username)

    now = now_ms()
    device_id = str(payload.device_id)
    with transaction(conn):
        if needs_rehash(row["password_hash"]):
            conn.execute("UPDATE agents SET password_hash = ? WHERE id = ?", (hash_password(payload.password), row["id"]))
        _touch_device(conn, device_id, row["id"], now)
        tokens = _issue_tokens(conn, settings, row, device_id, now)
    return _public(tokens)


@router.post("/refresh")
def refresh(payload: RefreshIn, request: Request, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    settings: Settings = request.app.state.settings
    now = now_ms()
    device_id = str(payload.device_id)
    error: str | None = None
    tokens: dict | None = None

    with transaction(conn):
        row = conn.execute(
            """
            SELECT rt.*, a.active, a.username, a.display_name, a.role
            FROM refresh_tokens rt JOIN agents a ON a.id = rt.agent_id
            WHERE rt.token_hash = ?
            """,
            (hash_refresh_token(payload.refresh_token),),
        ).fetchone()

        if row is None or row["device_id"] != device_id:
            error = "refresh_invalide"
        elif row["revoked_at"] is not None:
            in_grace = row["replaced_by"] is not None and now - row["revoked_at"] <= REFRESH_REUSE_GRACE_MS
            if in_grace and row["active"] and row["expires_at"] > now:
                # Le client n'a probablement jamais reçu la réponse précédente : on tourne à nouveau.
                conn.execute(
                    "UPDATE refresh_tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                    (now, row["replaced_by"]),
                )
            else:
                # Réutilisation d'un jeton déjà tourné : vol probable, on révoque toute la famille.
                conn.execute(
                    "UPDATE refresh_tokens SET revoked_at = ? WHERE agent_id = ? AND device_id = ? AND revoked_at IS NULL",
                    (now, row["agent_id"], row["device_id"]),
                )
                error = "refresh_revoque"
        elif row["expires_at"] <= now:
            error = "refresh_expire"
        elif not row["active"]:
            error = "agent_desactive"

        if error is None and row is not None:
            agent = {"id": row["agent_id"], "username": row["username"], "display_name": row["display_name"], "role": row["role"]}
            tokens = _issue_tokens(conn, settings, agent, device_id, now)  # type: ignore[arg-type]
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = COALESCE(revoked_at, ?), replaced_by = ? WHERE id = ?",
                (now, tokens["_refreshId"], row["id"]),
            )
            _touch_device(conn, device_id, row["agent_id"], now)

    if error is not None or tokens is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=error or "refresh_invalide")
    return _public(tokens)

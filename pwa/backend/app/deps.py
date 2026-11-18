"""Dépendances FastAPI partagées : connexion SQLite et agent authentifié."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Iterator

import jwt
from fastapi import Depends, HTTPException, Request, status

from .db import connect
from .security import decode_access_token


def get_conn(request: Request) -> Iterator[sqlite3.Connection]:
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


@dataclass(frozen=True)
class CurrentAgent:
    id: str
    device_id: str
    role: str
    display_name: str


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def current_agent(request: Request, conn: sqlite3.Connection = Depends(get_conn)) -> CurrentAgent:
    auth = request.headers.get("authorization", "")
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise _unauthorized("jeton_absent")
    try:
        claims = decode_access_token(request.app.state.settings.jwt_secret, token.strip())
    except jwt.ExpiredSignatureError:
        raise _unauthorized("jeton_expire")
    except jwt.PyJWTError:
        raise _unauthorized("jeton_invalide")
    row = conn.execute("SELECT id, role, active, display_name FROM agents WHERE id = ?", (claims.agent_id,)).fetchone()
    if row is None:
        raise _unauthorized("agent_inconnu")
    if not row["active"]:
        raise _unauthorized("agent_desactive")
    return CurrentAgent(id=row["id"], device_id=claims.device_id, role=row["role"], display_name=row["display_name"])

"""Gestion des comptes agents (utilisée par les scripts d'administration et les tests)."""

from __future__ import annotations

import sqlite3
import uuid

from .db import now_ms, transaction
from .security import hash_password

ROLES = ("agent", "validator", "admin")


def create_agent(
    conn: sqlite3.Connection,
    username: str,
    password: str,
    display_name: str,
    role: str = "agent",
    active: bool = True,
) -> str:
    if role not in ROLES:
        raise ValueError(f"rôle inconnu : {role}")
    if len(password) < 8:
        raise ValueError("mot de passe trop court (8 caractères minimum)")
    agent_id = str(uuid.uuid4())
    with transaction(conn):
        conn.execute(
            "INSERT INTO agents (id, username, display_name, password_hash, role, active, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (agent_id, username.strip().lower(), display_name.strip(), hash_password(password), role, int(active), now_ms()),
        )
    return agent_id


def set_active(conn: sqlite3.Connection, username: str, active: bool) -> bool:
    with transaction(conn):
        cur = conn.execute("UPDATE agents SET active = ? WHERE username = ?", (int(active), username))
        if not active:
            # Désactivation : révoque aussi tous ses refresh tokens.
            conn.execute(
                "UPDATE refresh_tokens SET revoked_at = ? WHERE revoked_at IS NULL AND agent_id = "
                "(SELECT id FROM agents WHERE username = ?)",
                (now_ms(), username),
            )
    return cur.rowcount == 1


def set_password(conn: sqlite3.Connection, username: str, password: str) -> bool:
    if len(password) < 8:
        raise ValueError("mot de passe trop court (8 caractères minimum)")
    with transaction(conn):
        cur = conn.execute("UPDATE agents SET password_hash = ? WHERE username = ?", (hash_password(password), username))
    return cur.rowcount == 1

"""Accès SQLite (mode WAL) avec le module standard sqlite3."""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
  id            TEXT PRIMARY KEY,
  username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
  display_name  TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('agent', 'validator', 'admin')),
  active        INTEGER NOT NULL DEFAULT 1,
  created_at    INTEGER NOT NULL
);

-- Un même téléphone peut être partagé par plusieurs agents : clé (id, agent_id).
CREATE TABLE IF NOT EXISTS devices (
  id            TEXT NOT NULL,
  agent_id      TEXT NOT NULL REFERENCES agents(id),
  first_seen_at INTEGER NOT NULL,
  last_seen_at  INTEGER NOT NULL,
  PRIMARY KEY (id, agent_id)
);

CREATE TABLE IF NOT EXISTS refresh_tokens (
  id          TEXT PRIMARY KEY,
  agent_id    TEXT NOT NULL REFERENCES agents(id),
  device_id   TEXT NOT NULL,
  token_hash  TEXT NOT NULL UNIQUE,
  expires_at  INTEGER NOT NULL,
  revoked_at  INTEGER,
  created_at  INTEGER NOT NULL,
  replaced_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_refresh_agent_device ON refresh_tokens(agent_id, device_id);

CREATE TABLE IF NOT EXISTS reports (
  id                 TEXT PRIMARY KEY,          -- UUID généré par le client (clé d'idempotence)
  agent_id           TEXT NOT NULL REFERENCES agents(id),
  device_id          TEXT NOT NULL,
  created_at_client  INTEGER NOT NULL,          -- ms, horloge de l'appareil
  received_at        INTEGER NOT NULL,          -- ms, horloge serveur
  category           TEXT NOT NULL,
  volume_estimate    TEXT NOT NULL,
  note               TEXT,
  lat                REAL,
  lon                REAL,
  accuracy_m         REAL,
  position_timestamp INTEGER,
  position_source    TEXT NOT NULL,
  position_status    TEXT NOT NULL,
  photo_path         TEXT,
  photo_sha256       TEXT,                      -- empreinte annoncée par le client
  photo_received_at  INTEGER,
  status             TEXT NOT NULL DEFAULT 'recu'
                     CHECK (status IN ('recu', 'a_verifier', 'confirme', 'fusionne', 'rejete')),
  flags              TEXT NOT NULL DEFAULT '[]' -- JSON
);
CREATE INDEX IF NOT EXISTS idx_reports_agent ON reports(agent_id);
CREATE INDEX IF NOT EXISTS idx_reports_dup ON reports(category, created_at_client);

-- Préparé pour le circuit de validation Laabal (pas d'interface dans ce périmètre).
CREATE TABLE IF NOT EXISTS report_decisions (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id  TEXT NOT NULL REFERENCES reports(id),
  team       TEXT NOT NULL,
  decided_at INTEGER NOT NULL,
  decision   TEXT NOT NULL,
  reason     TEXT
);

CREATE TABLE IF NOT EXISTS schema_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
"""


def now_ms() -> int:
    return int(time.time() * 1000)


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None : autocommit, transactions explicites via `transaction()`.
    conn = sqlite3.connect(db_path, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def init_db(db_path: Path) -> None:
    conn = connect(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT INTO schema_meta(key, value) VALUES ('version', ?) "
            "ON CONFLICT(key) DO NOTHING",
            (str(SCHEMA_VERSION),),
        )
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection, immediate: bool = True) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT (ROLLBACK si exception)."""
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")

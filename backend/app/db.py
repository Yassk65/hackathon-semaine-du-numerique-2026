"""Base SQLite (un seul fichier). Schéma documenté dans docs/CONTRAT_PWA_API.md §9."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS signalements (
  id            TEXT PRIMARY KEY,
  empreinte     TEXT NOT NULL,
  feature_json  TEXT NOT NULL,
  lon REAL NOT NULL, lat REAL NOT NULL,
  cree_le       TEXT NOT NULL,
  recu_le       TEXT NOT NULL,
  appareil      TEXT NOT NULL,
  equipe        TEXT,
  type_depot    TEXT NOT NULL,
  volume        TEXT NOT NULL,
  volume_m3     REAL NOT NULL,
  precision_m   REAL NOT NULL,
  origine       TEXT NOT NULL CHECK (origine IN ('synthetique','estimee','terrain')),
  canal         TEXT NOT NULL CHECK (canal IN ('pwa','lot','import_geojson')),
  statut        TEXT NOT NULL CHECK (statut IN ('recu','a_verifier','confirme','fusionne','rejete')),
  motifs_json   TEXT NOT NULL DEFAULT '[]',
  score_priorite REAL,
  fusionne_dans TEXT REFERENCES signalements(id),
  photo_sha256  TEXT,
  photo_recue   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_sig_appareil ON signalements(appareil, cree_le);
CREATE INDEX IF NOT EXISTS ix_sig_statut   ON signalements(statut);
CREATE INDEX IF NOT EXISTS ix_sig_lonlat   ON signalements(lon, lat);

CREATE TABLE IF NOT EXISTS photos (
  signalement_id TEXT PRIMARY KEY REFERENCES signalements(id),
  sha256  TEXT NOT NULL,
  octets  INTEGER NOT NULL,
  chemin  TEXT NOT NULL,
  recu_le TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_photos_sha ON photos(sha256);

CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  signalement_id TEXT NOT NULL REFERENCES signalements(id),
  decision  TEXT NOT NULL CHECK (decision IN ('confirmer','fusionner','rejeter','remettre_a_verifier')),
  motif     TEXT NOT NULL,
  cible_id  TEXT REFERENCES signalements(id),
  equipe    TEXT NOT NULL,
  decide_le TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  scenario   TEXT NOT NULL,
  calcule_le TEXT NOT NULL,
  plan_json  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rejets_techniques (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recu_le TEXT NOT NULL,
  canal   TEXT NOT NULL,
  source  TEXT,
  index_element INTEGER,
  code    TEXT NOT NULL,
  message TEXT NOT NULL,
  extrait TEXT
);
"""


def chemin_db() -> Path:
    return Path(os.environ.get("OUAGA_DB", config.DATA_DIR / "ouaga.sqlite"))


def connecter(chemin: Path | str | None = None) -> sqlite3.Connection:
    chemin = chemin or chemin_db()
    if str(chemin) != ":memory:":
        Path(chemin).parent.mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(chemin, check_same_thread=False, isolation_level=None)  # autocommit ; transactions explicites
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA foreign_keys = ON")
    cx.execute("PRAGMA journal_mode = WAL") if str(chemin) != ":memory:" else None
    cx.executescript(SCHEMA)
    return cx

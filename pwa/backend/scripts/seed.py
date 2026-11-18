"""Seed de démonstration : 3 agents de test (idempotent). NE PAS utiliser en production.

Usage : python scripts/seed.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.agents import create_agent  # noqa: E402
from app.config import Settings, load_settings  # noqa: E402
from app.db import connect, init_db  # noqa: E402

DEMO_PASSWORD = "laabal2026"
DEMO_AGENTS = [
    ("agent1", "Awa Kaboré", "agent"),
    ("agent2", "Issouf Ouédraogo", "agent"),
    ("superviseur", "Mariam Sawadogo", "validator"),
]


def seed(settings: Settings) -> None:
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        for username, name, role in DEMO_AGENTS:
            if conn.execute("SELECT 1 FROM agents WHERE username = ?", (username,)).fetchone():
                print(f"  {username} existe déjà")
                continue
            create_agent(conn, username, DEMO_PASSWORD, name, role)
            print(f"  {username} créé ({name}, {role})")
    finally:
        conn.close()
    print(f"Agents de démonstration prêts. Mot de passe commun : {DEMO_PASSWORD}")


if __name__ == "__main__":
    from scripts.init_env import ensure_env

    ensure_env()
    seed(load_settings())

"""Administration des comptes agents (pas d'inscription libre).

Exemples :
  python scripts/create_agent.py create --username awa --display-name "Awa Kaboré" [--role agent]
  python scripts/create_agent.py disable --username awa
  python scripts/create_agent.py enable --username awa
  python scripts/create_agent.py password --username awa
  python scripts/create_agent.py list

Le mot de passe est demandé de façon masquée (ou via --password pour l'automatisation).
"""

from __future__ import annotations

import argparse
import getpass
import os
import sqlite3
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.agents import ROLES, create_agent, set_active, set_password  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from scripts.init_env import ensure_env  # noqa: E402


def _ask_password(given: str | None) -> str:
    if given:
        return given
    pw = getpass.getpass("Mot de passe (8 caractères min.) : ")
    if pw != getpass.getpass("Confirmation : "):
        sys.exit("Les mots de passe ne correspondent pas.")
    return pw


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("--username", required=True)
    c.add_argument("--display-name", required=True)
    c.add_argument("--role", default="agent", choices=ROLES)
    c.add_argument("--password")
    for name in ("disable", "enable", "password"):
        p = sub.add_parser(name)
        p.add_argument("--username", required=True)
        if name == "password":
            p.add_argument("--password")
    sub.add_parser("list")
    args = parser.parse_args()

    if not os.environ.get("JWT_SECRET"):
        ensure_env()
    settings = load_settings()
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        if args.cmd == "create":
            try:
                agent_id = create_agent(conn, args.username, _ask_password(args.password), args.display_name, args.role)
            except sqlite3.IntegrityError:
                sys.exit(f"L'identifiant « {args.username} » existe déjà.")
            except ValueError as e:
                sys.exit(str(e))
            print(f"Agent créé : {args.username.lower()} ({agent_id})")
        elif args.cmd in ("disable", "enable"):
            ok = set_active(conn, args.username.lower(), args.cmd == "enable")
            print(("Agent désactivé" if args.cmd == "disable" else "Agent réactivé") if ok else "Agent introuvable")
        elif args.cmd == "password":
            ok = set_password(conn, args.username.lower(), _ask_password(args.password))
            print("Mot de passe changé" if ok else "Agent introuvable")
        elif args.cmd == "list":
            for r in conn.execute("SELECT username, display_name, role, active, id FROM agents ORDER BY username"):
                print(f"{r['username']:<16} {r['display_name']:<28} {r['role']:<10} {'actif' if r['active'] else 'INACTIF':<8} {r['id']}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

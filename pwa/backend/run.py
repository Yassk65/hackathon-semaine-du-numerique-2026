"""Lancement en une commande : `python run.py [--seed] [--reload]`.

- crée backend/.env avec un secret aléatoire s'il n'existe pas ;
- initialise la base SQLite (mode WAL) ;
- avec --seed : crée les 3 agents de démonstration (idempotent) ;
- démarre uvicorn sur HOST:PORT (127.0.0.1:8001 par défaut).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

from scripts.init_env import ensure_env  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", action="store_true", help="créer les agents de démonstration")
    parser.add_argument("--reload", action="store_true", help="rechargement auto (dev)")
    args = parser.parse_args()

    if ensure_env():
        print("backend/.env créé avec un JWT_SECRET aléatoire.")

    from app.config import load_settings
    from app.db import init_db

    settings = load_settings()
    init_db(settings.db_path)

    if args.seed:
        from scripts.seed import seed

        seed(settings)

    import uvicorn

    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8001")),
        reload=args.reload,
        app_dir=str(BACKEND_DIR),
    )


if __name__ == "__main__":
    main()

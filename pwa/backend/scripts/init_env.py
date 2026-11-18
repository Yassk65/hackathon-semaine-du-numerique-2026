"""Crée backend/.env à partir de .env.example avec un JWT_SECRET aléatoire (si absent)."""

from __future__ import annotations

import secrets
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def ensure_env() -> bool:
    env = BACKEND_DIR / ".env"
    if env.exists():
        return False
    template = (BACKEND_DIR / ".env.example").read_text(encoding="utf-8")
    secret = secrets.token_urlsafe(48)
    content = template.replace("JWT_SECRET=\n", f"JWT_SECRET={secret}\n", 1)
    env.write_text(content, encoding="utf-8")
    return True


if __name__ == "__main__":
    print("backend/.env créé." if ensure_env() else "backend/.env existe déjà, inchangé.")

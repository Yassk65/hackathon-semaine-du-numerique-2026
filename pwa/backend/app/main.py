"""Application FastAPI « Laabal – Signaler »."""

from __future__ import annotations

from typing import Iterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import Settings, load_settings
from .db import connect, init_db, now_ms


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.validate()
    init_db(settings.db_path)
    settings.photos_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="Laabal – Signaler", version="1.0.0")
    app.state.settings = settings

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Photo-Sha256"],
            allow_credentials=False,
            max_age=600,
        )

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "time": now_ms()}

    return app


def get_conn(request: Request) -> Iterator:
    """Dépendance FastAPI : une connexion SQLite par requête."""
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()

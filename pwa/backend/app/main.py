"""Application FastAPI « Laabal – Signaler »."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import auth, photos, pont, reports
from .config import Settings, load_settings
from .db import init_db, now_ms
from .errors import install_error_handlers
from .ratelimit import LoginLimiter
from .zone import load_zone


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.validate()
    init_db(settings.db_path)
    settings.photos_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="Laabal – Signaler", version="1.0.0")
    app.state.settings = settings
    app.state.zone = load_zone(settings.zone_file)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Photo-Sha256"],
            allow_credentials=False,
            max_age=600,
        )

    app.state.login_limiter = LoginLimiter(
        settings.login_ip_limit,
        settings.login_ip_window_s,
        settings.login_user_fail_limit,
        settings.login_user_window_s,
    )

    install_error_handlers(app)
    app.include_router(auth.router)
    app.include_router(reports.router)
    app.include_router(photos.router)
    app.include_router(pont.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "time": now_ms()}

    return app

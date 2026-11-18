"""Configuration lue depuis l'environnement (et un éventuel fichier .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _resolve(path: str) -> Path:
    p = Path(path)
    return p if p.is_absolute() else (BACKEND_DIR / p)


@dataclass
class Settings:
    jwt_secret: str
    db_path: Path
    photos_dir: Path
    zone_file: Path | None
    cors_origins: list[str] = field(default_factory=list)
    access_ttl_s: int = 900
    refresh_ttl_s: int = 30 * 24 * 3600
    max_photo_bytes: int = 3 * 1024 * 1024
    # Limitation de débit du login
    login_ip_limit: int = 30          # tentatives par IP
    login_ip_window_s: int = 300
    login_user_fail_limit: int = 10   # échecs par identifiant
    login_user_window_s: int = 900
    # Pont vers la plateforme de planification (vide = désactivé, voir app/pont.py)
    pont_cle: str = ""

    def validate(self) -> None:
        if not self.jwt_secret or len(self.jwt_secret) < 32:
            raise RuntimeError(
                "JWT_SECRET absent ou trop court (32 caractères minimum). "
                "Lancez `python scripts/init_env.py` pour générer backend/.env."
            )


def load_settings() -> Settings:
    load_dotenv(BACKEND_DIR / ".env")
    zone = os.getenv("ZONE_FILE", "config/zone.json")
    s = Settings(
        jwt_secret=os.getenv("JWT_SECRET", ""),
        db_path=_resolve(os.getenv("DB_PATH", "data/laabal.db")),
        photos_dir=_resolve(os.getenv("PHOTOS_DIR", "data/photos")),
        zone_file=_resolve(zone) if zone else None,
        cors_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()],
        access_ttl_s=int(os.getenv("ACCESS_TTL_S", "900")),
        refresh_ttl_s=int(os.getenv("REFRESH_TTL_S", str(30 * 24 * 3600))),
        pont_cle=os.getenv("PONT_CLE", "").strip(),
    )
    s.validate()
    return s

from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.agents import create_agent  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import connect  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security import create_access_token  # noqa: E402

DEVICE_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
DEVICE_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
PASSWORD = "motdepasse-test"

# Centre de Ouagadougou (dans la zone configurée)
OUAGA = (12.3714, -1.5197)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        jwt_secret="test-secret-" + "x" * 40,
        db_path=tmp_path / "test.db",
        photos_dir=tmp_path / "photos",
        zone_file=BACKEND_DIR / "config" / "zone.json",
        cors_origins=["http://localhost:5173"],
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def conn(settings, app):
    c = connect(settings.db_path)
    yield c
    c.close()


@pytest.fixture
def agents(conn) -> dict[str, str]:
    """Deux agents actifs + un inactif. Renvoie username -> id."""
    return {
        "alice": create_agent(conn, "alice", PASSWORD, "Alice Ouédraogo"),
        "bob": create_agent(conn, "bob", PASSWORD, "Bob Sawadogo"),
        "inactif": create_agent(conn, "inactif", PASSWORD, "Ancien Agent", active=False),
    }


@pytest.fixture
def auth(settings):
    """auth(agent_id, device_id) -> en-têtes Authorization avec un jeton d'accès valide."""

    def _auth(agent_id: str, device_id: str = DEVICE_A) -> dict[str, str]:
        token = create_access_token(settings.jwt_secret, agent_id, device_id, "agent", int(time.time()), 900)
        return {"Authorization": f"Bearer {token}"}

    return _auth


def report_payload(**over) -> dict:
    now = int(time.time() * 1000)
    p = {
        "id": str(uuid.uuid4()),
        "schemaVersion": 1,
        "deviceId": DEVICE_A,
        "createdAt": now - 60_000,
        "category": "depotoir_sauvage",
        "volumeEstimate": "moyen",
        "note": "Derrière le marché",
        "lat": OUAGA[0],
        "lon": OUAGA[1],
        "accuracyM": 8.0,
        "positionTimestamp": now - 61_000,
        "positionSource": "gps",
        "positionStatus": "ok",
        "photoSha256": None,
    }
    p.update(over)
    return p


def post_report(client: TestClient, headers: dict, payload: dict):
    return client.post("/api/reports", json=payload, headers={**headers, "Idempotency-Key": payload["id"]})

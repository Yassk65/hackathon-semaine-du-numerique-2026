from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.params.loader import charger

MAINTENANT = datetime(2026, 11, 18, 12, 0, tzinfo=UTC)


@pytest.fixture
def params():
    return charger()


@pytest.fixture
def client(tmp_path, params):
    app = create_app(chemin_db=tmp_path / "test.sqlite", params=params, maintenant=lambda: MAINTENANT,
                     dossier_photos=tmp_path / "photos")
    with TestClient(app) as c:
        yield c
